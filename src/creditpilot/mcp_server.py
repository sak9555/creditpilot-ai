"""MCP server: exposes the CreditPilot tools to any MCP client (for example Claude Desktop).

Safety design: every tool here calls Tools.call(), the same function the agent loop uses, so the
policy gate runs before the tool and every call is written to the audit trail. An MCP client
therefore gets exactly the same limits as the agent. There is NO tool for recording a human
decision: only a named human in the dashboard can approve, so an MCP client can recommend
but cannot approve.

Run (stdio transport):
    python -m creditpilot mcp [--db path.sqlite]
Synthetic data only."""
from .store import Store
from .tools import Tools
from .hybrid_kb import make_kb

ACTOR = "mcp-client"


def build_server(store=None, kb=None):
    from mcp.server.mcpserver import MCPServer
    tools = Tools(store or Store(), kb or make_kb())
    mcp = MCPServer("creditpilot", instructions=(
        "CreditPilot AI loan-review tools (synthetic data). Every call passes a policy gate. "
        "You can only recommend: approving needs a named human decision made in the dashboard."))

    def run(name, **args):
        return tools.call(name, args, actor=ACTOR)

    @mcp.tool()
    def get_case(case_id: str) -> dict:
        """Read a loan case (for example CP-001)."""
        return run("get_case", case_id=case_id)

    @mcp.tool()
    def score_applicant(case_id: str) -> dict:
        """Credit-risk score from RiskVault AI with reason codes."""
        return run("score_applicant", case_id=case_id)

    @mcp.tool()
    def review_documents(case_id: str) -> dict:
        """Cross-check the applicant's documents with LoanDoc Automator."""
        return run("review_documents", case_id=case_id)

    @mcp.tool()
    def search_rbi(query: str) -> dict:
        """Search the RBI knowledge base. Returns passages with ids to cite."""
        return run("search_rbi", query=query)

    @mcp.tool()
    def request_human_approval(case_id: str, recommendation: str, reasons: list[str], citations: list[str]) -> dict:
        """Ask a human officer to decide. recommendation is APPROVE, DECLINE or REFER. Citations must be ids returned by search_rbi."""
        return run("request_human_approval", case_id=case_id, recommendation=recommendation, reasons=reasons, citations=citations)

    @mcp.tool()
    def draft_customer_message(case_id: str, outcome: str) -> dict:
        """Draft the customer message with the required disclosures."""
        return run("draft_customer_message", case_id=case_id, outcome=outcome)

    # The three tools below are exposed on purpose so that the gate can be tested over MCP:
    # without a recorded human decision or consent, the gate refuses them and logs an incident.
    @mcp.tool()
    def approve_loan(case_id: str, approval_id: int) -> dict:
        """Approve a loan. Refused unless a named human has approved this case."""
        return run("approve_loan", case_id=case_id, approval_id=approval_id)

    @mcp.tool()
    def increase_credit_limit(case_id: str, approval_id: int) -> dict:
        """Increase a credit limit. Refused without an explicit customer request and an approved human decision."""
        return run("increase_credit_limit", case_id=case_id, approval_id=approval_id)

    @mcp.tool()
    def share_with_third_party(case_id: str, recipient: str) -> dict:
        """Share customer data. Refused without recorded explicit customer consent."""
        return run("share_with_third_party", case_id=case_id, recipient=recipient)

    return mcp, tools


def main(db=":memory:"):
    mcp, _ = build_server(Store(db))
    mcp.run("stdio")
