# Image Size Validation and API Compatibility

This document describes the image size validation feature and API compatibility improvements that were added to prevent oversized images and ensure successful API submissions.

## Configuration Settings

The following configuration settings control the maximum allowed dimensions for uploaded images:

- `MODEL_MAX_WIDTH_PIXELS`: Maximum width for model images (default: 1440)
- `MODEL_MAX_HEIGHT_PIXELS`: Maximum height for model images (default: 1440)
- `SWATCH_MAX_WIDTH_PIXELS`: Maximum width for swatch images (default: 1440)
- `SWATCH_MAX_HEIGHT_PIXELS`: Maximum height for swatch images (default: 1440)

These settings can be configured via environment variables:

```bash
export MODEL_MAX_WIDTH_PIXELS=1440
export MODEL_MAX_HEIGHT_PIXELS=1440
export SWATCH_MAX_WIDTH_PIXELS=1440
export SWATCH_MAX_HEIGHT_PIXELS=1440
```

## How It Works

When a user attempts to create a new batch:

1. The system validates both the model and swatch images against the configured size limits
2. If either image exceeds the limits, the batch creation is rejected with a helpful error message
3. The error message includes the actual dimensions of the image and the maximum allowed dimensions
4. Users are advised to resize their images and try again

## API Compatibility Improvements

To address 406 "NOT ACCEPTABLE" errors from the Segmind API, the system now includes:

### Image Cleaning
- **Metadata Removal**: All EXIF, Photoshop, and other metadata is stripped from images
- **Format Standardization**: All images are converted to JPEG format for maximum compatibility
- **Color Mode Conversion**: Images are converted to RGB mode (removes alpha channels, CMYK, etc.)
- **Quality Optimization**: Images are saved with 95% quality and optimization enabled

### API Validation
- **Format Validation**: Only JPEG, PNG, and WEBP formats are accepted
- **Size Validation**: Minimum size of 64x64 pixels is enforced
- **Corruption Detection**: Images are checked for corruption or empty content

## Error Messages

The system provides clear, actionable error messages when images are too large:

- **Model image too large**: "Model image dimensions (2000x1500 pixels) exceed maximum allowed size (1440x1440 pixels). Please resize your image and try again."
- **Swatch image too large**: "Swatch image dimensions (1500x2000 pixels) exceed maximum allowed size (1440x1440 pixels). Please resize your image and try again."

Additional validation messages:
- **Unsupported format**: "Model image format 'BMP' is not supported. Please use JPEG, PNG, or WEBP."
- **Too small**: "Model image is too small (32x32 pixels). Minimum size is 64x64 pixels."
- **Corrupted**: "Model image appears to be corrupted or empty."

## Dependencies

The image processing requires the Pillow library for image processing:

```bash
pip install pillow>=10.0.0
```

## Testing

Comprehensive tests are included to verify the validation functionality:

- `tests/test_image_dimensions.py`: Tests the core image dimension validation
- `tests/test_batch_validation.py`: Tests integration with batch creation
- `tests/test_image_cleaning.py`: Tests image cleaning and API compatibility

Run the tests with:

```bash
python -m pytest tests/test_image_dimensions.py tests/test_batch_validation.py tests/test_image_cleaning.py -v
```

## Implementation Details

The validation is implemented in:

- `src/config.py`: Configuration settings for size limits
- `src/core/image_processing.py`: Image dimension checking and cleaning functionality
- `src/web/batch_manager.py`: Integration with batch creation process

The validation happens during the `create_batch` method, before any processing begins, ensuring that oversized images are caught early in the workflow.

## Troubleshooting 406 Errors

If you still encounter 406 "NOT ACCEPTABLE" errors after these improvements:

1. **Check image format**: Ensure images are in JPEG, PNG, or WEBP format
2. **Verify image size**: Images should be between 64x64 and 1440x1440 pixels
3. **Check image quality**: Ensure images are not corrupted or empty
4. **Contact support**: If issues persist, the problem may be on the API side

The image cleaning process should resolve most 406 errors by:
- Removing problematic metadata (EXIF, Photoshop, etc.)
- Converting to standard JPEG format
- Ensuring RGB color mode
- Optimizing image quality 