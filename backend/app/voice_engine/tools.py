from datetime import datetime, timezone
from typing import Any, Dict, List

from google.genai import types
from sqlalchemy.orm import Session

from app.models import AuditLog, Business, BusinessAIConfig, Call, Customer


def get_gemini_tool_declarations(allowed_actions: List[str]) -> List[types.Tool]:
    """Build Gemini Live function declarations filtered by the tenant's allowed_actions_json."""
    allowed = set(allowed_actions or [])
    declarations: List[types.FunctionDeclaration] = []

    if "lookup_business_info" in allowed:
        declarations.append(
            types.FunctionDeclaration(
                name="lookup_business_info",
                description="Search approved business services, pricing, operating hours, and FAQs.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "query": types.Schema(
                            type=types.Type.STRING,
                            description="Keyword or topic the customer asked about.",
                        )
                    },
                    required=["query"],
                ),
            )
        )

    if "capture_customer_details" in allowed:
        declarations.append(
            types.FunctionDeclaration(
                name="capture_customer_details",
                description="Save verified customer details collected during the phone call.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "full_name": types.Schema(type=types.Type.STRING),
                        "preferred_language": types.Schema(type=types.Type.STRING),
                        "city": types.Schema(type=types.Type.STRING),
                        "note": types.Schema(type=types.Type.STRING),
                    },
                ),
            )
        )

    if "schedule_callback_request" in allowed:
        declarations.append(
            types.FunctionDeclaration(
                name="schedule_callback_request",
                description="Create an auditable human callback request in the business CRM.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "reason": types.Schema(type=types.Type.STRING),
                        "preferred_time_ist": types.Schema(type=types.Type.STRING),
                    },
                    required=["reason"],
                ),
            )
        )

    if "escalate_to_human" in allowed:
        declarations.append(
            types.FunctionDeclaration(
                name="escalate_to_human",
                description="Escalate the call or complaint to a human representative for urgent handling.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "reason": types.Schema(type=types.Type.STRING),
                        "urgency": types.Schema(
                            type=types.Type.STRING,
                            description="low, medium, high, or critical",
                        ),
                    },
                    required=["reason"],
                ),
            )
        )

    # Opt-out and polite call-end are always enabled for TRAI/user safety
    declarations.append(
        types.FunctionDeclaration(
            name="record_customer_opt_out",
            description="Immediately mark the customer as opted out of future outbound calls.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={"reason": types.Schema(type=types.Type.STRING)},
            ),
        )
    )
    declarations.append(
        types.FunctionDeclaration(
            name="end_call_politely",
            description="Mark the conversation complete after saying goodbye.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={"outcome_summary": types.Schema(type=types.Type.STRING)},
                required=["outcome_summary"],
            ),
        )
    )

    return [types.Tool(function_declarations=declarations)]


class DeterministicToolExecutor:
    """Executes AI-requested actions deterministically against the tenant-isolated database."""

    def __init__(self, db: Session, business: Business, ai_config: BusinessAIConfig, call: Call):
        self.db = db
        self.business = business
        self.ai_config = ai_config
        self.call = call
        self.should_hangup = False

    def execute(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        allowed = set(self.ai_config.allowed_actions_json or [])
        always_allowed = {"record_customer_opt_out", "end_call_politely"}
        if name not in allowed and name not in always_allowed:
            self._audit(name, args, status="denied")
            return {"confirmed": False, "error": f"Action '{name}' is disabled for this business."}

        handler = getattr(self, f"_tool_{name}", None)
        if not handler:
            self._audit(name, args, status="failed")
            return {"confirmed": False, "error": f"Unknown tool '{name}'."}

        try:
            result = handler(args or {})
            self._audit(name, {"args": args, "result": result}, status="success")
            self.db.commit()
            return result
        except Exception as exc:
            self.db.rollback()
            self._audit(name, {"args": args, "error": str(exc)}, status="failed")
            self.db.commit()
            return {"confirmed": False, "error": str(exc)}

    def _audit(self, action: str, details: Dict[str, Any], status: str = "success") -> None:
        self.db.add(
            AuditLog(
                business_id=self.business.id,
                call_id=self.call.id,
                actor_type="ai_tool",
                actor_id=self.ai_config.agent_name,
                action=action,
                details_json=details,
                status=status,
            )
        )

    def _tool_lookup_business_info(self, args: Dict[str, Any]) -> Dict[str, Any]:
        query = str(args.get("query") or "").lower().strip()
        services = [
            s
            for s in (self.business.services_json or [])
            if not query or query in str(s).lower()
        ]
        faqs = [
            f
            for f in (self.business.faqs_json or [])
            if not query or query in str(f).lower()
        ]
        return {
            "confirmed": True,
            "business_name": self.business.name,
            "operating_hours": self.business.operating_hours_json,
            "matching_services": services or self.business.services_json,
            "matching_faqs": faqs or self.business.faqs_json,
        }

    def _tool_capture_customer_details(self, args: Dict[str, Any]) -> Dict[str, Any]:
        customer = self.db.get(Customer, self.call.customer_id) if self.call.customer_id else None
        if not customer and self.call.from_number:
            customer = Customer(
                business_id=self.business.id,
                full_name=str(args.get("full_name") or "Inbound Caller"),
                phone_e164=self.call.from_number,
                consent_status="pending",
                consent_source="inbound_call",
            )
            self.db.add(customer)
            self.db.flush()
            self.call.customer_id = customer.id

        if not customer:
            return {"confirmed": False, "error": "No customer record or phone number available."}

        if args.get("full_name"):
            customer.full_name = str(args["full_name"]).strip()
        if args.get("preferred_language"):
            customer.preferred_language = str(args["preferred_language"]).strip()
        if args.get("city"):
            customer.city = str(args["city"]).strip()
        if args.get("note"):
            prefix = f"{customer.notes}\n" if customer.notes else ""
            customer.notes = f"{prefix}[Call {self.call.id[:8]}] {args['note']}"

        return {"confirmed": True, "customer_id": customer.id, "full_name": customer.full_name}

    def _tool_schedule_callback_request(self, args: Dict[str, Any]) -> Dict[str, Any]:
        reason = str(args.get("reason") or "Customer requested a callback")
        pref_time = str(args.get("preferred_time_ist") or "Next available IST slot")
        self.call.human_followup_status = "open"
        self.call.escalation_reason = f"Callback requested ({pref_time}): {reason}"
        if self.call.customer_id:
            cust = self.db.get(Customer, self.call.customer_id)
            if cust:
                cust.followup_status = "pending"
        return {
            "confirmed": True,
            "reference_id": f"CB-{self.call.id[:8].upper()}",
            "preferred_time_ist": pref_time,
        }

    def _tool_escalate_to_human(self, args: Dict[str, Any]) -> Dict[str, Any]:
        reason = str(args.get("reason") or "Customer requested human assistance")
        urgency = str(args.get("urgency") or "high")
        self.call.escalation_requested = True
        self.call.escalation_reason = f"[{urgency.upper()}] {reason}"
        self.call.human_followup_status = "open"
        self.call.status = "escalated"
        if self.call.customer_id:
            cust = self.db.get(Customer, self.call.customer_id)
            if cust:
                cust.followup_status = "pending"
        return {
            "confirmed": True,
            "ticket_id": f"ESC-{self.call.id[:8].upper()}",
            "urgency": urgency,
        }

    def _tool_record_customer_opt_out(self, args: Dict[str, Any]) -> Dict[str, Any]:
        if self.call.customer_id:
            cust = self.db.get(Customer, self.call.customer_id)
            if cust:
                cust.consent_status = "opted_out"
                cust.consent_updated_at = datetime.now(timezone.utc)
                cust.consent_source = f"voice_opt_out:{args.get('reason') or 'caller_request'}"
                return {"confirmed": True, "customer_id": cust.id, "consent_status": "opted_out"}
        return {"confirmed": True, "consent_status": "opted_out_logged"}

    def _tool_end_call_politely(self, args: Dict[str, Any]) -> Dict[str, Any]:
        summary = str(args.get("outcome_summary") or "").strip()
        if summary:
            self.call.summary_short = summary
        self.should_hangup = True
        return {"confirmed": True, "closing": True}
