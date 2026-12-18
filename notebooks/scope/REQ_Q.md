# Open Scope Questions


## Dev Team Questions
- [x] **Will the user-provided prompt be compulsory for image generation?**  
  ➤ Users can either enter a descriptive prompt or just provide a garment name (e.g., "shirt", "skirt").

- [x] **For failed images, can we revisit or change the user-provided prompt?**  
  ➤ Failed batches can be retried manually, but prompts can not be modified later on.

- [x] **Do we really need the favorites on the batch processing page? What real purpose does it serve?**  
  ➤ Yes. It allows junior users to shortlist the best images, which can then be reviewed and finalized by a manager.

- [x] **What stats are to be displayed on the dashboard, and how interactive do we want it to be?**  
  ➤ Only basic metrics: images generated today, yesterday, this week, and this month. Dashboard is not deeply interactive—just basic batch listing and status updates.

- [x] **The current UI doesn't incorporate reasoning—how would that work? Are we required to generate more images and then select a few? Is this a multi-step process that iterates on the user prompt? If so, when to stop?**  
  ➤ No iteration. The reasoning model only flags low-quality images using a negative marker (e.g., a red icon). It does not auto-select, suggest retries, or generate new prompts.

- [x] **Purge mechanism?**  
  ➤ Yes. Image retention is configured via a setting (default: 365 days). Images are stored locally, and the app is designed to auto-purge after the configured duration.

- [x] **Example of the type of prompts that we will receive?**  
  ➤ Examples:
    - Simple: `"skirt"`, `"shirt"`
    - Descriptive: `"Change the pattern on the shirt but leave the collar a solid light blue."`

- [x] **Are we supposed to limit the changes in image generation to replacing patterns or swatches, or can it be anything (i.e., background change or pose change)?**  
  ➤ No restrictions. Prompts can include any visual modifications—background, pose, model features, etc.




## Project Lead's Questions
- [ ] What service will we use for generating the images?  Sora?  Do we need a test/comparison?  Pricing?  This only matters incide the Fabric Fusion MCP Server
- [ ] The SOW mentions a requirement for "Integration with AI reasoning models for automated image critique and selection".  This is not manifest in the current UI prototype and probably needs to be in some sense.


## Developer's Questions
- [ ] What types of fabric swatches and model photography will be uploaded?
- [ ] What resolution and format are expected for input fabric swatches and model photos?
- [ ] Will new model photos be added regularly, or is there a fixed library?
- [ ] Should image generation support different poses or model types (e.g., male/female, standing/sitting)?
- [ ] Who are the end users (e.g., marketing team, e-commerce staff)? How tech-savvy are they?
- [ ] What permission level will primary users need?
- [ ] How many users will interact with the system simultaneously?
- [ ] What are the batch sizes they typically need to run?
- [ ] Should users be able to reprocess failed images?
- [ ] What criteria should the AI reasoning model use to “select” the best image (e.g., clarity, symmetry, garment alignment)?
- [ ] Should users be able to override AI selections?
- [ ] Are there compliance requirements for AI-generated images (e.g., watermarks, disclaimers)?
- [ ] Should generated images be auto-tagged or categorized?
- [ ] What metadata should be stored with each output image (e.g., SKU, timestamp)?
- [ ] Should the system allow version control or image reprocessing?
- [ ] What authentication method is preferred? (OTP, SSO or role-based access control)?
- [ ] Will the OTP system link to corporate email, SMS, or another identity provider?
- [ ] Will there be different permission levels (e.g., admin, standard user, viewer)?
- [ ] What is the expected turnaround time per batch (e.g., 50 images)?
- [ ] What types of notifications are needed for batch success/failure?
- [ ] Should users receive real-time notifications or batch completion emails?
- [ ] Will there be a usage dashboard for tracking the $0.65/image cost?
- [ ] Do users need a credit or approval system for initiating batches over a certain size?
- [ ] What diagnostics, user managmeent and logs should be included for admin use?
- [ ] Should there be support for handling shadows, texture warping and body fit alignnment
- [ ] Admin tools for inviting/creating suers and assigning roles
- [ ] View all batches with status indicators and retry options
- [ ] Dashboard alerts for failed batches or image generation




