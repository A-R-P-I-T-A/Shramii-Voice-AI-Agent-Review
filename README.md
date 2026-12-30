# Shramii Voice AI Agent | Arpita Das, NIT Silchar

**AI/ML internship assignment review edition.** This is a mock-data appliance repair system. It confirms appointments, collects details in English/Hindi, allocates eligible technicians and sends urgent/unclear cases to a human. Application and backend source are provided; no real customer data, passwords, API keys or live service credentials are included.

## Review deliverables

- [Three-minute demo](deliverables/Shramii_Demo_3_Minutes.mp4)
- [Agent flow diagram](deliverables/Agent_Flow_Diagram.pdf)
- [One-page integration design](deliverables/Integration_Design.pdf)
- [Eight test case results](deliverables/Test_Case_Results.pdf)
- [Ten JSONL training examples](deliverables/Training_Examples.jsonl)
- [Database verification](deliverables/Database_Verification.pdf)
- [Reviewer quick start](deliverables/Reviewer_Quick_Start.pdf)
- [Actual test evidence JSON](deliverables/Eight_Test_Cases_Detailed.json)
- [LangSmith traces](deliverables/LangSmith_Traces.md)

## Setup from a clean clone

Requirements: Python 3.12, PostgreSQL 17+ and MongoDB 8+ (other compatible versions may work). Use disposable local services and mock customer data. No API key is required to run the text simulation; to demonstrate live model calls, provide your own Gemini API key in the ignored .env file. The supplied evidence is from real Gemini/LangChain and LangSmith runs.

Option A: with Docker Compose (install Docker separately; this starts database services bound only to loopback):

~~~powershell
docker compose up -d
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m backend.access reviewer@example.test
.\.venv\Scripts\python.exe -m backend.portal
~~~

Read the generated local admin password in .local/admin-password.txt. Open http://127.0.0.1:8790/ and http://127.0.0.1:8790/admin on the computer running the app. The first launch initializes the date-scoped PostgreSQL schema and MongoDB collections with 10 visits, 3 technicians and 4 standby customers; subsequent restarts retain the service-day workspace. These are **local**, not remotely accessible links.

On macOS/Linux use python3.12 -m venv .venv, then .venv/bin/python and cp .env.example .env. If you already have PostgreSQL and MongoDB, use option B: skip Docker, set PG_DSN and MONGO_URI in .env to your dedicated disposable instances, then follow the remaining steps. Database role must have schema-creation rights. Never expose the database ports to the public Internet. See SECURITY.md.

## Reproduce compulsory execution

~~~powershell
.\.venv\Scripts\python.exe -m tests.check
.\.venv\Scripts\python.exe -m unittest tests.security_checks tests.interruptions tests.studio tests.replies tests.policy tests.business tests.spoken -v
~~~

The Test Lab in the admin UI executes each of the same eight cases in an isolated workspace. Each result shows actual input, response, graph route, database records, reason, timings, and pass/fail. CLI tests use disposable test schemas; do not point them at real customer databases. To reproduce genuine model/tracing use your owned GOOGLE_API_KEY, LANGSMITH_API_KEY, LANGSMITH_PROJECT and correct LANGSMITH_ENDPOINT. Set LANGSMITH_TRACING=true; run python -m tests.live with mock data. It verifies an English/Hindi confirmation, grounded FAQ, and both a successful and deliberate failed trace. The underlying code is actual LangGraph, LangChain, PostgreSQL and MongoDB even when local extraction is used for offline simulation.

## Requirements mapped to implementation

| Assignment requirement | Implementation | Evidence |
|---|---|---|
| 10 visits, 3 technicians, 4 waiting customers | acceptance/schema.sql; backend/studio.sql | Reviewer quick start / DB verification |
| Calling agent: 1/2/3, invalid key, no answer; save every answer | backend/graph.py calling/classify; backend/voice.py | Detailed cases 1–3; demo |
| Detail agent: problem, landmark, slot, English or Hindi; structured JSON | backend/graph.py detail/collect; backend/language.py Details | DB verification; 10 JSONL examples |
| Decision: schedule, eligible FIFO waiting-list refill, urgent/unclear human review, reason | backend/store.py book/refill; backend/graph.py decision/handoff/audit | cases 3–8; DB verification |
| LangGraph state, three agents, conditional graph and human handoff | backend/graph.py StateGraph | flow diagram; detailed case routes |
| LangChain prompts, model and structured format | backend/language.py ChatPromptTemplate, structured output | actual live model evidence |
| RAG FAQ/price list, unknown escalation | data/faq.json; backend/language.py retrieve/answer | case 7; actual INR 249 FAQ retrieval |
| LangSmith successful and failed run | tests/live.py | LangSmith trace links |
| PostgreSQL persistent customers, visits, technicians, waiting list, call responses, schedule | acceptance/schema.sql; backend/studio.sql; backend/store.py | database verification and schedule query |
| MongoDB transcript, extracted JSON, decision log, human cases | backend/graph.py audit; backend/store.py | database verification and handoff query |
| No double booking | acceptance/schema.sql unique_block; backend/studio.sql unique_active_visit_block | actual duplicate violation |
| All eight exact scenarios | tests/check.py, backend/scenarios.py | 8/8 current detailed results |
| Ten valid JSONL examples; no training required | submission/samples.jsonl | Training_Examples.jsonl |
| One-page integration design of APIs, webhooks, data and failures | backend/portal.py, backend/voice.py | Integration_Design.pdf |

PostgreSQL is the authority for structured operational records and atomic scheduling, with foreign keys, transactional changes and a partial unique index for active technician time blocks. MongoDB stores evolving conversational documents with variable structured details, transcript turns, decision reasons and trace metadata; a query on human=true retrieves escalations.

## Phone mode and privacy

The default review run uses **simulation only**. No real phone calls can occur without your own Twilio trial credentials, verified consenting recipient, explicit consent checkbox and signed callback URL. Only callback port 8791 may be tunneled through HTTPS. Live mode is not a public website. For an optional local trial, read SECURITY.md, configure your own keys and run python -m backend.live. Do not expose the service desk or databases. No real user or account credentials are distributed.

## Attribution

Submission by Arpita Das (GitHub A-R-P-I-T-A), NIT Silchar. Repository development included collaboration by GitHub user Swap-ux, local build work and AI-assisted implementation/testing. This reviewer edition is a source snapshot based on enhancements commit e7e7f9f; the private development repository preserves the original commit history and authorship. No license is newly granted by this publication. The bundled Manrope and DM Sans font license files remain in frontend/.
## Clean-directory acceptance verification

The reviewer snapshot was installed into a new Python 3.12 virtual environment using requirements.lock, and pip check reported no broken requirements. New disposable PostgreSQL and MongoDB databases were initialized; all eight exact CLI cases, standby refill, duplicate-booking rejection and the portal startup/admin check passed. The fresh app exposed 10 visits, 3 technicians and 4 waitlist entries; real calling was disabled. See deliverables/Clean_Install_Acceptance.txt and Clean_Install_App_Check.txt for actual output. The optional Docker Compose file was not started on the prepared laptop (Docker was unavailable); the equivalent dedicated local database setup was verified. The public LangSmith JSON endpoints were also independently verified from a fresh, unauthenticated browser; use the direct JSON links if the graphical viewer is unavailable.
