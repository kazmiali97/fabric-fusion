# Architectural Requirements for Acme Apparel

## Environments and Integrations

- Deployed to a (new) PROD01 server in Northwind Studio's azure environment
- User testing may be conducted in the PROD01 environment
- Use OpenAI, new tokens generated specifically for this project
  - Use Sora for image merge
- File storage is local on the server itself.  PROD01 server should be partitioned with substantial disk space (at least 20g available for image storage)
- PROD01 should be provisoned with weekly backups retained for 3 months.

## Project Milestones

- Project Start
- Feature Complete - available in a DevShared environment for internal testing and appears to have all functions and interfaces (may have bugs as long as they are non-obstructing)
- Production Use - client indicates acceptance of the finished software in the production environment
- End Support - 60 days after the "Production Use" milestone

## Automated Testing and Error Logs

- There are no strict requirements for automated testing on this project.
- Errors should be written clearly to an error log file in the LOG_DIR including date, time, and any other useful data to help troubleshoot.

## Queueing of Jobs

- System will need to be able to queue work to process one batch at a time to the third party image processing service.

## Configuration File Items

- model file

  - Max and Min Resolution Limits  - error if upload outside these parameters
  - Max and min pixel sizes

- swatch file

  - Max and min resolution limits - error if upload outside these parameters
  - Max and min pixel sizes

- Image API Connection Info

  - API Key - proceed using Sora as the image generation service.  This may change at a later date, so please keep this relatively encapsulated to make future change of the service simple.

- Retain image days - files older than this should be periodically purged.  Starting value is probably 365

- LOG_DIR - location where log files should be written (probably `volatiles/logs` by default )

- MAX_IMAGES_PER_USER_DAY - maximum number of images that a single user can request/generate per day, enforced at batch creation time (generates error message.)


## About CLI Services
- The application uses a small CLI program for image generation and related functions
- The CLI program handles the core image processing operations that were previously managed through MCP services
- This approach simplifies the architecture while maintaining the same functionality
- The CLI program can be invoked directly or through the web application interface

## Prototypes

- UI Prototype [REQ_UI_PROTO.html](REQ_UI_PROTO.html).  Note that the UI prototype should be treated as a functional description and not a style-design (see [these notes about how to interpret the user interface prototype](ui_prototypes/readme-ui_prototype_folder.md) )
- Core image processing engine [CLI Fabric Fusion](arch_req/PROTO_mcp_fabric_fusion.py) - does the work of taking two input images and producing one or more output images, probably by sending data off to an image processing service.  This engine also keeps a SQLite database where all requests/generations are logged and provides a tool for retrieving those logs.  This is the envisioned place from which activity logs will be produced.

## Example Files
- [Example Model Image](arch_req/examples/example_model.webp) - Sample model image for testing
- [Example Swatch Image](arch_req/examples/example_swatch.webp) - Sample fabric swatch image for testing
- [Result Image 001](arch_req/examples/result_001.png) - Example output image 1
- [Result Image 002](arch_req/examples/result_002.png) - Example output image 2
- [Result Image 003](arch_req/examples/result_003.png) - Example output image 3
- [Result Image 004](arch_req/examples/result_004.png) - Example output image 4


## Log File Format

The user interface shows the ability to download a log file.  Below is a table describing the fields of such log files.  The data from this log file should come from the **CLI Fabric Fusion** subsystem.  You can also look at a [mock-up of the log file](arch_req/examples/example_log_output.csv)


| **Column Name**        | **Type**         | **Description**                          |
| ---------------------- | ---------------- | ---------------------------------------- |
| batch_id               | Integer          | Unique, sequential ID for the batch      |
| batch_nickname         | String           | Human-assigned nickname for the batch    |
| batch_start_datetime   | DateTime         | Batch processing start timestamp         |
| batch_finish_datetime  | DateTime         | Batch processing finish timestamp        |
| image_seq_num          | Integer          | Sequential image number within the batch |
| model_image_filename   | String           | Model image file name                    |
| swatch_image_filename  | String           | Fabric swatch image file name            |
| output_image_filename  | String           | Output/generated image file name         |
| image_start_datetime   | DateTime         | Image generation start timestamp         |
| image_duration_seconds | Float            | Time to generate image, in seconds       |
| image_success          | Integer (0 or 1) | Success indicator (1=success, 0=failure) |
| log_message            | String           | Flexible field for comments or metadata  |

## Entity Relationship Diagram

The following ER diagram shows the core entities and their relationships in the Acme Apparel Product Catalog Image Merger system. For detailed entity descriptions, attributes, and business rules, see the [Logical Entities Summary](arch_req/logical_entities_summary.md).

```mermaid
erDiagram
    BATCH {
        string batch_id PK
        string name
        datetime created_at
        string created_by
        int images_per_batch
        string status
    }
    
    MODEL_IMAGE {
        string model_image_id PK
        string original_filename
        string file_path
    }
    
    FABRIC_SWATCH_IMAGE {
        string swatch_image_id PK
        string original_filename
        string file_path
    }
    
    GENERATED_IMAGE {
        string generated_image_id PK
        string file_path
        string status
        datetime created_at
        boolean is_favorite
    }
    
    ERROR {
        string error_id PK
        string batch_id FK
        string error_message
        string error_type
        datetime created_at
    }
    
    USER {
        string user_id PK
        string email
        boolean is_enabled
        boolean is_admin
    }
    
    %% Relationships
    BATCH ||--o{ GENERATED_IMAGE : "has many"
    BATCH ||--o{ ERROR : "has many"
    BATCH }o--|| MODEL_IMAGE : "has one"
    BATCH }o--|| FABRIC_SWATCH_IMAGE : "has one"
    USER ||--o{ BATCH : "creates many"
    MODEL_IMAGE ||--o{ BATCH : "belongs to many"
    FABRIC_SWATCH_IMAGE ||--o{ BATCH : "belongs to many"
```

**Core Entities:**
- **BATCH**: Top-level organizing entity representing a unique combination of Model Image and Fabric Swatch Image
- **MODEL_IMAGE**: Base photographs of people in plain garments
- **FABRIC_SWATCH_IMAGE**: Pattern/design images to apply
- **GENERATED_IMAGE**: AI-generated results
- **ERROR**: Error tracking for failed operations
- **USER**: System users with authentication

**Key Relationships:**
- Each Batch has one Model Image and one Fabric Swatch Image
- Batches generate multiple Generated Images
- Batches can have multiple Errors
- Users create Batches (but all users can access any batch)
- Model Images and Fabric Swatch Images can belong to multiple Batches

