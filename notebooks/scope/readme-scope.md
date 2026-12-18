# AcmeApparel Fabric Fusion Project Scope Overview

## Key Documents
- [Open Scope Questions](REQ_Q.md)
- [Scope of Work](REQ_SOW.md)
- [Architecture Requirements](arch_req/REQ_ARCH.md)
- [Product Requirements](prod_req/REQ_PRD.md)
- [UI Prototype](ui_prototypes/REQ_PROTO.html)  
  
### Suggested Reading Order

```mermaid
flowchart TD
    REQ_SOW --> UI_PROTOTYPE
    UI_PROTOTYPE --> REQ_PRD
    REQ_PRD --> REQ_ARCH
```

## About this folder and subfolders

For summary of the formal sccope of work that governs with the client see the README.md file at the root of this project.  However, as with most projects executed by Northwind Studio, the formal SOW provides only a limited understanding of the envisioned scope of work.  The fuller scope of work is ultimately determined by the project manager and is documented in several major assets:

- **Formal scope of work** and change orders: (absolute authority but often vague)
- **UI Prototype(s):** (implies the functionality and structure but developers are expected to improve on design, workflow, and make minor field changes)
- **Product Requirements Document:** (details functional capability of the system that may not be apparent from the prototype)
- **Architecture Requirements Document:** (details technical approach expected)
- **V0.0** a rapid AI-coded implementation of the system which should be accompanied by a commentary on which pieces of the AI generated code appear worthy of incorporation in the actual system



_Note to Product Manager:_ Please prefer to use markdown, mermaid notation, and other LLM-friendly formats to document these things to make it easier for developers to use them as input to AI.
