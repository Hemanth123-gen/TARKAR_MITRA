# 3 Agents · HackFusion 4.0 Submission · Takrar Mitra

**Team:** 3 Agents (RGUKT RK Valley) · **Project:** Takrar Mitra, an agentic AI grievance system in Marathi, Hindi and English for the Nanded District Collector pilot.

**Live app:** https://takrarmitra.duckdns.org · **API docs:** https://takrarmitra.duckdns.org/api/docs · **Repository:** https://github.com/Hemanth123-gen/TARKAR_MITRA

| Folder | Contents |
| :--- | :--- |
| [01_Source_Code/](01_Source_Code) | `Frontend/` (Next.js 16, React 19), `Backend/` (FastAPI, LangGraph agents, security), `Database/` (seed data, policy updates, schema), `Other_Files/` (GPU and CPU voice workers, OPA policies, Docker/infra, n8n, Android app, scripts, tests, `.env.example`) |
| [02_Documentation/](02_Documentation) | [README.md](02_Documentation/README.md) (project, features, tech, architecture, setup, incomplete features), [Project_Overview.pdf](02_Documentation/Project_Overview.pdf), [Architecture_Diagram.png](02_Documentation/Architecture_Diagram.png) |
| [03_Demo/Screenshots/](03_Demo/Screenshots) | 19 screenshots: citizen, officer, supervisor, admin, policy update, injection guard, photos, mobile |
| [04_Test_Cases/](04_Test_Cases) | [Test_Cases.pdf](04_Test_Cases/Test_Cases.pdf) (442 unit, 92 live, 85 OPA tests, latency, demo cases) and [Sample_Test_Data/](04_Test_Cases/Sample_Test_Data) |
| [05_Presentation/](05_Presentation) | [Project_Presentation.pptx](05_Presentation/Project_Presentation.pptx) |
| [06_Setup_Instructions/](06_Setup_Instructions) | [Installation_Guide.md](06_Setup_Instructions/Installation_Guide.md), [Requirements.txt](06_Setup_Instructions/Requirements.txt), [Environment_Configuration.md](06_Setup_Instructions/Environment_Configuration.md) |

## The 7 extensions: where to see them

| # | Extension | Code | Test | Demo |
| :-: | :--- | :--- | :--- | :--- |
| 1 | Live rule updates | `Backend/app/policy_updates/`, `Other_Files/policies/` | Test_Cases.pdf §2 | Screenshots 16, 17 |
| 2 | Prompt-injection guard | `Backend/app/security/injection.py` | test_injection (46 cases) | Screenshot 11 |
| 3 | Multi-department linked tasks | `Backend/app/linked_tasks/`, `Other_Files/policies/rego/` | test_linked_tasks | Test_Cases.pdf |
| 4 | Before/after photo checks | `Backend/app/evidence/` | test_evidence | Screenshot 12 |
| 5 | Offline-first submit | `Frontend/src/lib/pending-submit.ts`, idempotency keys | test_live_core, test_live_followup | Test_Cases.pdf |
| 6 | Recurring problems | `Backend/app/hotspots/` | test_recurring_hotspots | Screenshot 18 |
| 7 | SLA escalation | `Backend/app/escalation/`, `Backend/app/services/sla_service.py` | test_sla_and_webhooks | Screenshot 13 |

The source code here is a copy of the repository's root folders (`frontend/`, `backend/`, `database/`, …), which are what CI tests and the live server runs. Secrets are never committed; see `06_Setup_Instructions/Environment_Configuration.md`.
