#!/bin/bash
# Simple shell script wrapper for generating images

# Set default log directory if not set
export LOG_DIR=${LOG_DIR:-/tmp}

# Function to show usage
show_usage() {
    echo "Usage: $0 <model_image> <swatch_image> <output_path> [options]"
    echo ""
    echo "Options:"
    echo "  --quantity N        Number of images to generate (default: 1)"
    echo "  --instructions TEXT Processing instructions"
    echo "  --log-message TEXT  Optional log message"
    echo "  --log-dir DIR       Log directory (default: /tmp)"
    echo ""
    echo "Examples:"
    echo "  $0 model.jpg swatch.jpg volatile/output/result_001.jpg"
    echo "  $0 model.jpg swatch.jpg volatile/output/result_001.jpg --quantity 3"
    echo "  $0 fake_test.jpg swatch.jpg volatile/output/result_001.jpg --instructions 'Test mode'"
}

# Check if we have the minimum required arguments
if [ $# -lt 3 ]; then
    show_usage
    exit 1
fi

MODEL_IMAGE="$1"
SWATCH_IMAGE="$2"
OUTPUT_PATH="$3"
shift 3

# Parse optional arguments
QUANTITY=1
INSTRUCTIONS="Merge swatch onto model"
LOG_MESSAGE=""
LOG_DIR="${LOG_DIR:-/tmp}"

while [[ $# -gt 0 ]]; do
    case $1 in
        --quantity)
            QUANTITY="$2"
            shift 2
            ;;
        --instructions)
            INSTRUCTIONS="$2"
            shift 2
            ;;
        --log-message)
            LOG_MESSAGE="$2"
            shift 2
            ;;
        --log-dir)
            LOG_DIR="$2"
            shift 2
            ;;
        *)
            echo "Unknown option: $1"
            show_usage
            exit 1
            ;;
    esac
done

# Run the generation using the new CLI format
python generate_image.py --log-dir "$LOG_DIR" merge "$MODEL_IMAGE" "$SWATCH_IMAGE" "$OUTPUT_PATH" \
    --instructions "$INSTRUCTIONS" \
    --quantity "$QUANTITY" \
    --log-message "$LOG_MESSAGE" 