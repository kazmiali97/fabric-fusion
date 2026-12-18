# Logical Entities Summary - Product Catalog Image Merger

**Date:** January 2025  
**Source:** UI Prototype Analysis & Scope of Work  
**System:** Acme Apparel Product Catalog Image Merger

---

## Overview

This document summarizes the logical entities identified in the Product Catalog Image Merger system based on analysis of the UI prototype (`REQ_UI_PROTO_01.html`) and the scope of work document (`REQ_SOW.md`).

The system is designed to automate the generation of marketing-ready catalog images by merging fabric swatch patterns onto model photography using advanced AI, enabling Acme Apparel to quickly promote new products without expensive professional photography.

---

## Core Entities

### 1. **Batch**
**Purpose:** Represents a unique combination of a Model Image and a Fabric Swatch Image. Batches are the top level organizing entry in the user interface "Dashboard" area.

**Key Attributes:**
- `batch_id` (unique identifier)
- `name` (batch name like "Summer Splash Collection")
- `created_at` (timestamp)
- `created_by` (email of the user who created it)
- `images_per_batch` (number of initial generation attempts for this model/swatch combination)
- `status` (QUEUED, PROCESSING, DONE, ERROR)

**Relationships:**
- Has one Model Image
- Has one Fabric Swatch Image
- Has many Generated Images
- Has many Errors (when status is ERROR)

**Note:** While a user creates a batch, batches are global entities accessible to all users. Any user can access and manipulate any batch in the system.

### 2. **Model Image**
**Purpose:** Base photograph of a person wearing a plain garment, intended to be combined with a fabric swatch image during merge.

**Attributes:**
- `model_image_id` (unique identifier)
- `original_filename` (original filename for UI display)
- `file_path` (location of file on local filesystem)

**Relationships:**
- Belongs to many Batches

### 3. **Fabric Swatch Image**
**Purpose:** Pattern/design image to be applied to the model's garment

**Attributes:**
- `swatch_image_id` (unique identifier)
- `original_filename` (original filename for UI display)
- `file_path` (location of file on local filesystem)

**Relationships:**
- Belongs to many Batches

### 4. **Generated Image**
**Purpose:** AI-generated result combining model + swatch pattern

**Attributes:**
- `generated_image_id` (unique identifier)
- `file_path` (location of file on local filesystem)
- `status` (QUEUED, PROCESSING, DONE, ERROR)
- `created_at` (timestamp when the generated image file was created)
- `is_favorite` (indicates whether any user has "hearted" the image - not tied to specific user)

**Relationships:**
- Belongs to one Batch

### 5. **Error**
**Purpose:** Tracks error details for failed operations

**Attributes:**
- `error_id` (unique identifier)
- `batch_id` (foreign key to Batch)
- `error_message` (detailed error description)
- `error_type` (classification of error type)
- `created_at` (timestamp when error occurred)

**Relationships:**
- Belongs to one Batch

---

## Supporting Entities

### 6. **User** (implied from SOW)
**Purpose:** System user with authentication

**Attributes:**
- `user_id` (unique identifier)
- `email`
- `is_enabled` (allows deactivating user)
- `is_admin`

**Relationships:**
- Creates many Batches (but batches are globally accessible)

---

## Key Business Rules

1. **Batch Creation:** Requires model image, swatch image, batch name, and number of generation attempts
2. **Status Flow:** QUEUED → PROCESSING → DONE | ERROR
3. **Image Generation:** Configurable number of initial attempts (2, 4, 6, 8) controlled by `images_per_batch`
4. **Favorites:** Subset of generated images that can be downloaded as zipfile
5. **Additional Requests:** Can request more generation attempts after completion
6. **File Management:** Supports multiple image formats (JPEG/JPG, PNG, webp)
7. **Global Access:** All batches are accessible to all users regardless of who created them
8. **Error Logging:** All errors are logged with detailed information for debugging

---

## Technical Considerations

- **Authentication:** One-time password system
- **File Storage:** Azure cloud storage integration
- **Background Processing:** Scalable batch execution with error handling
- **AI Integration:** Advanced image generation and reasoning models
- **Scalability:** Azure-based architecture for production deployment

---

*This summary provides the foundation for system architecture design and database schema planning.* 



