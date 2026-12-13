# DeskMate AI

### Voice-First Agentic AI for Enterprise Workplace Support

DeskMate AI is a multilingual, voice-first workplace IT
support assistant powered by Google Gemini Live API.

It enables employees to interact with enterprise IT
infrastructure using natural language while maintaining
human oversight over sensitive infrastructure operations.

Built for the Google Gemini innovation competition.

## Problem Statement

Traditional enterprise IT support relies heavily on
manual troubleshooting, service desk tickets and
administrative intervention.

Employees frequently experience virtual desktop issues
that require IT support, resulting in productivity loss
and increased operational overhead.

DeskMate AI explores how agentic AI can simplify
workplace support while maintaining operational safety.

## Key Features

- Real-time voice interaction using Gemini Live API
- Multilingual conversational assistance
- Natural language intent recognition
- Gemini function calling
- Real Azure Virtual Desktop session discovery
- Human-approved AVD session logoff
- Cross-cloud integration between Google Cloud and Azure
- Secure credential management
- Time-limited action approvals
- Session ownership and identity validation
- Cancellation without infrastructure changes
- Backend execution and verification reporting

## Architecture and workflow

![DeskMate AI Architecture](architecture.png)

```mermaid
flowchart TD
    A[Employee - Voice or Text] <-->|WebSocket| B[DeskMate AI - Cloud Run]
    B <-->|Real-time Audio and Function Calling| C[Gemini Live API]
    B --> D[Prepare Safety Gate]
    D --> E[Human Approval]
    E -->|Cancel| F[No Changes Made]
    E -->|Confirm| G[Commit Safety Gate]
    G --> H[Microsoft Azure Management API]
    H --> I[Azure Virtual Desktop]
    B --> J[Google Secret Manager]
    J -->|Azure Credentials| B
    B <-->|Access Token| K[Microsoft Entra ID]
    I --> L[Session Verification]
    L --> B
    B --> M[Cloud Logging]
```

## Technology Stack

| Component | Technology |
|---|---|
| Generative AI | Google Gemini Live API |
| AI model | Gemini 2.5 Flash Native Audio |
| Application hosting | Google Cloud Run |
| Backend | Python and FastAPI |
| Frontend | HTML, CSS and JavaScript |
| Real-time communication | WebSocket |
| Credential management | Google Secret Manager |
| Azure authentication | Microsoft Entra ID |
| Infrastructure integration | Azure Management REST API |
| Virtual desktop platform | Azure Virtual Desktop |
| Logging | Google Cloud Logging |
| Containerization | Docker |

## Core Innovation: Prepare and Commit Safety Gates

DeskMate AI separates AI-driven intent recognition
from infrastructure execution.

Gemini cannot directly execute a destructive
infrastructure operation.

### Prepare Phase

1. Identify the requested operation.
2. Retrieve the target AVD session.
3. Validate the configured user and host pool.
4. Validate session state and creation timestamp.
5. Generate a unique pending action identifier.
6. Display the target and potential impact.
7. Request explicit human approval.

### Commit Phase

1. Validate the pending action identifier.
2. Check the 120-second approval expiry.
3. Consume the pending approval.
4. Revalidate the target session.
5. Execute the approved Azure operation.
6. Attempt post-execution verification.
7. Report the backend outcome and record logs.

If the user cancels, no infrastructure operation
is performed.

## Prototype Versions

### Public Demonstration

The demo directory contains a simulated AVD environment
that allows users to experience Gemini Live interaction
and the human approval workflow without accessing
private enterprise infrastructure.

## Try DeskMate AI

Experience DeskMate AI directly from your browser.

**Live Demo:** [Launch DeskMate AI](https://deskmate-ai-517115204772.asia-south1.run.app)

**Demo Password:** `DeskMate2026`

The public demo uses Google Gemini Live API for real-time voice interaction and a simulated Azure Virtual Desktop environment to demonstrate the human approval and infrastructure automation workflow.

No real enterprise infrastructure is accessed or modified through this public demonstration.

For the best experience, use Google Chrome or Microsoft Edge and allow microphone access.

### Private Live Integration

The live-avd directory contains the real Azure
Virtual Desktop integration.

This version supports actual session discovery and
human-approved session logoff for a configured test user.

The live deployment is intentionally private.

## Repository Structure

    deskmate-ai/
    |-- demo/
    |   |-- main.py
    |   |-- index.html
    |   |-- requirements.txt
    |   |-- Dockerfile
    |-- live-avd/
    |   |-- main.py
    |   |-- avd.py
    |   |-- index.html
    |   |-- requirements.txt
    |   |-- Dockerfile
    |-- architecture/
    |-- .env.example
    |-- .gitignore
    |-- README.md

## Getting Started

### Prerequisites

- Google Cloud project with billing enabled
- Vertex AI API
- Cloud Run API
- Cloud Build API
- Artifact Registry API
- Secret Manager API
- Google Cloud CLI
- Python 3.12 or compatible runtime

For the live AVD integration:

- Microsoft Azure subscription
- Azure Virtual Desktop host pool
- Microsoft Entra application registration
- Appropriate Azure RBAC permissions
- Dedicated test user and session

### Configuration

Refer to .env.example for the required environment
variables.

Environment variables must be configured explicitly.
The application does not automatically load .env files.

Never commit actual credentials or access tokens.

Store Azure client credentials and application passwords
in a secure secret management service.

Live AVD operations require AVD_MODE=live.

### Deploying the Demo

    cd demo

    gcloud run deploy deskmate-ai \
      --source . \
      --region asia-south1 \
      --no-allow-unauthenticated \
      --set-env-vars "GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID,GEMINI_LOCATION=us-central1,GEMINI_MODEL=gemini-live-2.5-flash-native-audio"

Configure DEMO_PASSWORD securely before connecting.

The Cloud Run service account requires appropriate
Vertex AI permissions.

Model availability and supported regions may vary.

### Deploying the Live AVD Integration

Configure the Azure environment variables listed in
.env.example and inject the Azure client secret
through Google Secret Manager.

Deploy the live-avd directory as a separate private
Cloud Run service.

Use an authenticated Cloud Run proxy to access it.

Never expose the live infrastructure integration
through an unauthenticated public endpoint.

## Prototype Testing Results

| Test | Result |
|---|---|
| Gemini Live voice interaction | Passed |
| Gemini function calling | Passed |
| Azure authentication | Passed |
| Real AVD session discovery | Passed |
| Prepare safety gate | Passed |
| Human approval screen | Passed |
| Cancellation workflow | Passed |
| Real AVD session logoff | Passed - observed by developer |
| Automated post-logoff verification | Requires improvement |

## Security Considerations

- Credentials are externalized from source code.
- Azure access is restricted to a configured host pool.
- Operations are restricted to a configured test user.
- Sensitive operations require explicit confirmation.
- Pending approvals expire after 120 seconds.
- Session identity is revalidated before execution.
- The live deployment is private.
- Backend results distinguish verified and unverified outcomes.

## Known Limitations

- Approval state is currently stored in memory.
- Individual employee Entra ID authentication is not implemented.
- The configured test-user restriction is not equivalent
  to authenticated employee identity verification.
- Automated post-logoff verification requires improvement.
- Cross-cloud API calls introduce response latency.
- Durable audit records and distributed execution locking
  are not yet implemented.
- Generative AI may produce unsupported action claims.
  System instructions have been strengthened, but the
  updated instructions require further runtime testing.
- This is a functional prototype, not a production-ready
  enterprise support platform.

## Future Roadmap

- Microsoft Intune device management integration
- ServiceNow incident management integration
- Individual employee authentication with Entra ID
- Firestore-based persistent approval state
- Durable audit trails
- Enhanced operation verification
- Azure access token caching
- Enterprise policy-based authorization
- Additional workplace troubleshooting capabilities
- Integration with enterprise collaboration platforms

## Vision

DeskMate AI aims to transform workplace IT support
from reactive ticket-based assistance into proactive,
conversational and safely governed agentic AI.

The goal is not simply to automate IT operations,
but to make AI-driven infrastructure actions
controlled, transparent and accountable.

## Author

Amal K Abraham
We are part of "Digital Workplace Heroes" team in Hack2Skill

Designed and developed with AI-assisted development
as part of a Google Gemini Enterprise innovation competition
prototype.

