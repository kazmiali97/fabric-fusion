# One-Liner MCP Server Usage

Yes, you can absolutely invoke the MCP server to generate images using simple one-liner commands! Here are several ways to do it:

## Method 1: Shell Script (Easiest)

```bash
# Basic usage
./generate.sh model.jpg swatch.jpg volatile/output/result_001.jpg

# Generate multiple images
./generate.sh model.jpg swatch.jpg volatile/output/result_001.jpg --quantity 5

# With custom instructions
./generate.sh model.jpg swatch.jpg volatile/output/result_001.jpg --instructions "Apply floral pattern to dress"

# Test mode (using fake_ prefix)
./generate.sh fake_model.jpg swatch.jpg volatile/output/result_001.jpg --quantity 3

# With custom log directory
LOG_DIR=/var/log ./generate.sh model.jpg swatch.jpg volatile/output/result_001.jpg
```

## Method 2: Direct Python Script

```bash
# Basic usage
python generate_image.py model.jpg swatch.jpg volatile/output/result_001.jpg

# With all options
python generate_image.py model.jpg swatch.jpg volatile/output/result_001.jpg \
    --quantity 3 \
    --instructions "Merge pattern onto garment" \
    --log-message "Production batch" \
    --log-dir /tmp
```

## Method 3: MCP Client (JSON-RPC)

```bash
# Generate images via MCP protocol
python mcp_client.py merge_swatch \
    --model-image model.jpg \
    --swatch-image swatch.jpg \
    --output-path volatile/output/result_001.jpg \
    --quantity 2

# Predict processing time
python mcp_client.py predict_processing_seconds --quantity 5

# List logs
python mcp_client.py list_logs --begin-date 2024-01-01 --end-date 2024-12-31
```

## Method 4: Direct Function Call

You can also create your own simple script:

```python
#!/usr/bin/env python3
import asyncio
import sys
sys.path.insert(0, 'src')
from src.core.image_processing import ImageProcessor

async def quick_generate():
    processor = ImageProcessor()
    result = await processor.merge_swatch_batch(
        model_image="model.jpg",
        swatch_image="swatch.jpg", 
        instructions="Merge pattern",
        quantity=1,
        output_path="volatile/output/result_001.jpg"
    )
    print(f"Generated {len(result['results'])} images")

asyncio.run(quick_generate())
```

## Examples

### Test Mode (Fast, No API Calls)
```bash
# Create test files
mkdir -p tests/test_images
echo "fake model" > tests/test_images/fake_model.jpg
echo "swatch" > tests/test_images/swatch.jpg

# Generate test images (instant)
./generate.sh tests/test_images/fake_model.jpg tests/test_images/swatch.jpg volatile/output/test_001.jpg --quantity 3
```

### Production Mode (Real API Calls)
```bash
# Generate real merged images
./generate.sh real_model.jpg fabric_swatch.jpg volatile/output/prod_001.jpg --quantity 5
```

### Batch Processing
```bash
# Process multiple combinations
for model in models/*.jpg; do
    for swatch in swatches/*.jpg; do
        output="volatile/output/$(basename $model .jpg)_$(basename $swatch .jpg).jpg"
        ./generate.sh "$model" "$swatch" "$output"
    done
done
```

## Environment Variables

- `LOG_DIR`: Directory for log files (default: `/tmp`)
- `PYTHONPATH`: Add `src` to include the modules

## Notes

1. **Testing Mode**: Files starting with `fake_` trigger testing mode (instant copy, no API calls)
2. **Logging**: All operations are logged to SQLite database in `LOG_DIR`
3. **Output**: Files are automatically numbered (001, 002, etc.)
4. **Error Handling**: Failed operations are logged but don't stop the batch

## Quick Start

```bash
# Set up environment
export LOG_DIR=/tmp

# Create test files
mkdir -p tests/test_images volatile/output
echo "fake model" > tests/test_images/fake_model.jpg
echo "swatch" > tests/test_images/swatch.jpg

# Generate test images
./generate.sh tests/test_images/fake_model.jpg tests/test_images/swatch.jpg volatile/output/result_001.jpg --quantity 3

# Check results
ls -la volatile/output/
```

The one-liner approach makes it very easy to integrate into scripts, CI/CD pipelines, or batch processing workflows! 