"""
Simplified domain methods for image processing operations.
"""

import asyncio
import time
import datetime
import os
import shutil
import requests
import base64
import json
import io
import warnings
from typing import Dict, Any, Optional, Tuple
from pathlib import Path
import logging
from totodev.llm.simple_llm_prompt import SimpleLLMPrompt
# Suppress SSL warnings when verification is disabled
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


def get_image_dimensions(image_path: str) -> Tuple[int, int]:
    """Get the width and height of an image."""
    if not PIL_AVAILABLE:
        raise Exception("PIL/Pillow is required for image dimension validation")
    
    try:
        with Image.open(image_path) as img:
            return img.size  # Returns (width, height)
    except Exception as e:
        raise Exception(f"Could not open image {image_path}: {str(e)}")


def validate_image_dimensions(image_path: str, max_width: int, max_height: int, image_type: str = "image") -> None:
    """Validate that an image meets size requirements."""
    width, height = get_image_dimensions(image_path)
    
    if width > max_width or height > max_height:
        raise Exception(
            f"{image_type.capitalize()} image dimensions ({width}x{height} pixels) exceed maximum allowed size "
            f"({max_width}x{max_height} pixels). Please resize your image and try again."
        )


def validate_image_for_api(image_path: str, image_type: str = "image") -> None:
    """Validate that an image is suitable for API submission."""
    try:
        with Image.open(image_path) as img:
            _check_image_format(img, image_type)
            _check_image_size(img, image_type)
            _check_image_corruption(img, image_type)
            
    except Exception as e:
        if "not supported" in str(e) or "too small" in str(e) or "corrupted" in str(e):
            raise e
        else:
            raise Exception(f"Could not validate {image_type} image: {str(e)}")


def validate_cad_file(cad_path: str) -> None:
    """Validate that a CAD file is in a supported format."""
    supported_extensions = ['.ai', '.eps', '.svg', '.pdf','.jpg','.jpeg','.png','.webp']
    file_ext = Path(cad_path).suffix.lower()
    
    if file_ext not in supported_extensions:
        raise Exception(
            f"CAD file format '{file_ext}' is not supported. "
            f"Please use one of the following formats: {', '.join(supported_extensions)}"
        )
    
    if not os.path.exists(cad_path):
        raise FileNotFoundError(f"CAD file not found: {cad_path}")
    
    # Check if file is empty
    if os.path.getsize(cad_path) == 0:
        raise Exception("CAD file appears to be empty")


def _check_image_format(img: Image.Image, image_type: str) -> None:
    """Check if image format is supported."""
    if img.format not in ['JPEG', 'PNG', 'WEBP']:
        raise Exception(f"{image_type.capitalize()} image format '{img.format}' is not supported. Please use JPEG, PNG, or WEBP.")


def _check_image_size(img: Image.Image, image_type: str) -> None:
    """Check if image size meets minimum requirements."""
    if img.size[0] < 64 or img.size[1] < 64:
        raise Exception(f"{image_type.capitalize()} image is too small ({img.size[0]}x{img.size[1]} pixels). Minimum size is 64x64 pixels.")


def _check_image_corruption(img: Image.Image, image_type: str) -> None:
    """Check if image is corrupted or empty."""
    if img.size[0] == 0 or img.size[1] == 0:
        raise Exception(f"{image_type.capitalize()} image appears to be corrupted or empty.")


def get_image_url(image_path: str, base_url: str = None) -> str:
    """Convert local image file to URL for API upload."""
    if base_url:
        return _create_web_app_url(image_path, base_url)
    
    return _create_base64_data_url(image_path)


def _create_web_app_url(image_path: str, base_url: str) -> str:
    """Create a web app URL for the image."""
    filename = os.path.basename(image_path)
    return f"{base_url}/uploads/{filename}"


def _create_base64_data_url(image_path: str) -> str:
    """Create a base64 data URL for the image."""
    with Image.open(image_path) as img:
        clean_img = _prepare_clean_image(img)
        buffer = _save_image_to_buffer(clean_img)
        encoded_string = base64.b64encode(buffer.getvalue()).decode()
        return f"data:image/jpeg;base64,{encoded_string}"


def _prepare_clean_image(img: Image.Image) -> Image.Image:
    """Prepare a clean image without metadata."""
    if img.mode != 'RGB':
        img = img.convert('RGB')
    
    clean_img = Image.new('RGB', img.size)
    clean_img.paste(img, (0, 0))
    return clean_img


def _save_image_to_buffer(img: Image.Image) -> io.BytesIO:
    """Save image to a buffer in JPEG format."""
    buffer = io.BytesIO()
    img.save(buffer, format='JPEG', quality=95, optimize=True)
    buffer.seek(0)
    return buffer


def _validate_segmind_inputs(model_image: str, swatch_image: str) -> Tuple[bool, bool]:
    """Validate Segmind API inputs and determine if they are URLs or local files."""
    model_is_url = _is_url(model_image)
    swatch_is_url = _is_url(swatch_image)
    
    _validate_local_files(model_image, swatch_image, model_is_url, swatch_is_url)
    
    return model_is_url, swatch_is_url


def _is_url(input_str: str) -> bool:
    """Check if input string is a URL."""
    return input_str.startswith(('http://', 'https://', 'data:'))


def _validate_local_files(model_image: str, swatch_image: str, model_is_url: bool, swatch_is_url: bool) -> None:
    """Validate local files before processing."""
    if not model_is_url:
        validate_image_for_api(model_image, "model")
    if not swatch_is_url:
        validate_image_for_api(swatch_image, "swatch")


def _prepare_segmind_request(model_image: str, swatch_image: str, 
                           model_is_url: bool, swatch_is_url: bool,
                           garment_type: str, segmind_api_key: str) -> Tuple[dict, dict]:
    """Prepare the Segmind API request data and headers."""
    model_url = _get_image_url_for_request(model_image, model_is_url)
    fabric_url = _get_image_url_for_request(swatch_image, swatch_is_url)
    
    headers = _create_segmind_headers(segmind_api_key)
    data = _create_segmind_data(model_url, fabric_url, garment_type)
    
    return headers, data


def _get_image_url_for_request(image_path: str, is_url: bool) -> str:
    """Get image URL for API request."""
    return image_path if is_url else get_image_url(image_path)


def _create_segmind_headers(segmind_api_key: str) -> dict:
    """Create headers for Segmind API request."""
    return {
        "x-api-key": segmind_api_key,
        "Content-Type": "application/json"
    }


def _create_segmind_data(model_url: str, fabric_url: str, garment_type: str) -> dict:
    """Create data payload for Segmind API request."""
    return {
        "model_image": model_url,
        "fabric_image": fabric_url,
        "select_dress": garment_type
    }


async def _poll_segmind_job(poll_url: str, headers: dict, timeout_minutes: int) -> str:
    """Poll the Segmind API job for completion."""
    poll_interval_seconds = 4
    max_attempts = _calculate_max_attempts(timeout_minutes, poll_interval_seconds)
    
    for attempt in range(max_attempts):
        await asyncio.sleep(poll_interval_seconds)
        
        poll_data = await _make_poll_request(poll_url, headers)
        status = poll_data.get("status", "")
        
        if _is_job_complete(status):
            return _extract_output_url(poll_data)
        elif _is_job_failed(status):
            _handle_job_failure(poll_data, status)
    
    raise Exception(f"Segmind API timeout - job did not complete within {timeout_minutes} minutes")


def _calculate_max_attempts(timeout_minutes: int, poll_interval_seconds: int) -> int:
    """Calculate maximum number of polling attempts."""
    return (timeout_minutes * 60) // poll_interval_seconds


async def _make_poll_request(poll_url: str, headers: dict) -> dict:
    """Make a poll request to check job status."""
    try:
        return await _make_verified_request(poll_url, headers)
    except Exception as ssl_error:
        return await _make_unverified_request(poll_url, headers, ssl_error)


async def _make_verified_request(url: str, headers: dict) -> dict:
    """Make request with SSL verification."""
    response = requests.get(url, headers=headers, verify=True)
    response.raise_for_status()
    return response.json()


async def _make_unverified_request(url: str, headers: dict, ssl_error: Exception) -> dict:
    """Make request without SSL verification."""
    try:
        response = requests.get(url, headers=headers, verify=False)
        response.raise_for_status()
        return response.json()
    except Exception as fallback_error:
        raise Exception(f"Failed to poll Segmind API at {url} with and without SSL verification: {str(ssl_error)} -> {str(fallback_error)}")


def _is_job_complete(status: str) -> bool:
    """Check if job is complete."""
    return status in ["SUCCEEDED", "COMPLETED"]


def _is_job_failed(status: str) -> bool:
    """Check if job has failed."""
    return status in ["FAILED", "CANCELLED"]


def _handle_job_failure(poll_data: dict, status: str) -> None:
    """Handle job failure by raising appropriate exception."""
    error_msg = poll_data.get("error", "Unknown error")
    raise Exception(f"Segmind API job {status.lower()}: {error_msg}")


def _extract_output_url(poll_data: dict) -> str:
    """Extract the output image URL from Segmind API response."""
    output_url = _get_direct_output_url(poll_data)
    
    if not output_url:
        output_url = _parse_output_field(poll_data)
    
    if not output_url:
        raise Exception("API succeeded but no output_image URL returned")
    
    return output_url


def _get_direct_output_url(poll_data: dict) -> str:
    """Get output URL directly from response."""
    return poll_data.get("output_image")


def _parse_output_field(poll_data: dict) -> str:
    """Parse output field to find image URL."""
    if "output" not in poll_data:
        return None
    
    try:
        output_data = json.loads(poll_data["output"])
        return _find_image_in_output(output_data)
    except json.JSONDecodeError:
        return None


def _find_image_in_output(output_data: list) -> str:
    """Find image URL in output data."""
    for item in output_data:
        if item.get("keyname") == "output_image":
            return item.get("value", {}).get("data")
    return None


async def call_segmind_api(
    model_image: str, 
    swatch_image: str, 
    garment_type: str = "shirt", 
    timeout_minutes: int = 4,
    segmind_api_key: str = None,
    segmind_api_url: str = None
) -> str:
    """Call Segmind AI Fabric Pattern Changer API to merge model and swatch images."""
    if not segmind_api_key:
        raise Exception("SEGMIND_API_KEY environment variable not set")
    
    model_is_url, swatch_is_url = _validate_segmind_inputs(model_image, swatch_image)
    headers, data = _prepare_segmind_request(
        model_image, swatch_image, model_is_url, swatch_is_url,
        garment_type, segmind_api_key
    )
    
    response = await _make_initial_segmind_request(segmind_api_url, data, headers)
    result = response.json()
    
    return await _handle_segmind_response(result, headers, timeout_minutes)


async def _make_initial_segmind_request(api_url: str, data: dict, headers: dict) -> requests.Response:
    """Make initial request to Segmind API."""
    try:
        return await _make_verified_post_request(api_url, data, headers)
    except Exception as ssl_error:
        return await _make_unverified_post_request(api_url, data, headers, ssl_error)


async def _make_verified_post_request(url: str, data: dict, headers: dict) -> requests.Response:
    """Make POST request with SSL verification."""
    response = requests.post(url, json=data, headers=headers, verify=True)
    response.raise_for_status()
    return response


async def _make_unverified_post_request(url: str, data: dict, headers: dict, ssl_error: Exception) -> requests.Response:
    """Make POST request without SSL verification."""
    try:
        response = requests.post(url, json=data, headers=headers, verify=False)
        response.raise_for_status()
        return response
    except Exception as fallback_error:
        raise Exception(f"Failed to call Segmind API at {url} with and without SSL verification: {str(ssl_error)} -> {str(fallback_error)}")


async def _handle_segmind_response(result: dict, headers: dict, timeout_minutes: int) -> str:
    """Handle Segmind API response."""
    if "poll_url" in result:
        return await _poll_segmind_job(result["poll_url"], headers, timeout_minutes)
    elif "output_image" in result:
        return result["output_image"]
    else:
        raise Exception(f"Unexpected Segmind API response format: {result}")


def _validate_gemini_api_key(gemini_api_key: str) -> None:
    """Validate that Gemini API key is provided."""
    if not gemini_api_key:
        raise Exception("GEMINI_API_KEY environment variable not set")


def _import_gemini_client() -> Tuple[Any, Any]:
    """Import Gemini client libraries with proper error handling."""
    try:
        from google import genai as genai  # type: ignore
        from google.genai import types  # type: ignore
        return genai, types
    except Exception as import_error:
        raise Exception(
            "Google GenAI client not installed. Please add 'google-genai' to dependencies."
        ) from import_error


def _infer_mime_from_pil(bytes_data: bytes) -> str:
    """Infer MIME type from image bytes using PIL."""
    if not PIL_AVAILABLE:
        return 'image/jpeg'
    
    try:
        with Image.open(io.BytesIO(bytes_data)) as img:
            return _get_mime_from_format(img.format)
    except Exception:
        return 'image/jpeg'


def _get_mime_from_format(img_format: str) -> str:
    """Get MIME type from image format."""
    if not img_format:
        return 'image/jpeg'
    
    format_mime_map = {
        'PNG': 'image/png',
        'WEBP': 'image/webp',
        'GIF': 'image/gif',
        'JPEG': 'image/jpeg',
        'JPG': 'image/jpeg',
        'BMP': 'image/bmp',
        'TIFF': 'image/tiff',
        'ICO': 'image/x-icon'
    }
    
    return format_mime_map.get(img_format.upper(), 'image/jpeg')


async def _download_image_bytes(url: str) -> Tuple[bytes, str]:
    """Download image bytes from URL."""
    try:
        response = await requests.get(url, verify=True)
        response.raise_for_status()
        data = response.content
        mime = response.headers.get('Content-Type') or _infer_mime_from_pil(data)
        return data, _normalize_mime_type(mime)
    except Exception as e:
        try:
            response = await requests.get(url, verify=False)
            response.raise_for_status()
            data = response.content
            mime = response.headers.get('Content-Type') or _infer_mime_from_pil(data)
            return data, _normalize_mime_type(mime)
        except Exception as fallback_error:
            raise Exception(f"Failed to download image from {url}: {str(e)} -> {str(fallback_error)}")

def _load_image_bytes_and_mime(image_source: str) -> Tuple[bytes, str]:
    """Load image bytes and determine MIME type from various sources."""
    if image_source.startswith('data:image/'):
        return _load_data_uri_image(image_source)
    
    if _is_http_url(image_source):
        return _load_http_image(image_source)
    
    return _load_local_image(image_source)


def _load_data_uri_image(image_source: str) -> Tuple[bytes, str]:
    """Load image from data URI."""
    try:
        header, b64 = image_source.split(',', 1)
        mime = header.split(';')[0].split(':', 1)[1]
        data = base64.b64decode(b64)
        return data, mime
    except Exception:
        return base64.b64decode(image_source.split(',', 1)[-1]), 'image/jpeg'


def _is_http_url(image_source: str) -> bool:
    """Check if image source is an HTTP URL."""
    return image_source.startswith(('http://', 'https://'))


def _load_http_image(image_source: str) -> Tuple[bytes, str]:
    """Load image from HTTP URL."""
    try:
        return _load_verified_http_image(image_source)
    except Exception as ssl_error:
        return _load_unverified_http_image(image_source, ssl_error)


def _load_verified_http_image(image_source: str) -> Tuple[bytes, str]:
    """Load image from HTTP URL with SSL verification."""
    resp = requests.get(image_source, timeout=30, verify=True)
    resp.raise_for_status()
    return _process_http_response(resp)


def _load_unverified_http_image(image_source: str, ssl_error: Exception) -> Tuple[bytes, str]:
    """Load image from HTTP URL without SSL verification."""
    try:
        logging.warning(f"SSL verification failed for {image_source}, retrying without SSL verification: {str(ssl_error)}")
        resp = requests.get(image_source, timeout=30, verify=False)
        resp.raise_for_status()
        return _process_http_response(resp)
    except Exception as fallback_error:
        raise Exception(f"Failed to load image from {image_source} with and without SSL verification: {str(ssl_error)} -> {str(fallback_error)}")


def _process_http_response(resp: requests.Response) -> Tuple[bytes, str]:
    """Process HTTP response to extract image data and MIME type."""
    data = resp.content
    mime = resp.headers.get('Content-Type') or _infer_mime_from_pil(data)
    normalized_mime = _normalize_mime_type(mime)
    return data, normalized_mime


def _normalize_mime_type(mime: str) -> str:
    """Normalize MIME type by removing parameters."""
    if ';' in mime:
        mime = mime.split(';', 1)[0].strip()
    
    # Never return application/octet-stream for images
    if mime == 'application/octet-stream':
        return 'image/jpeg'
    
    return mime


def _load_local_image(image_source: str) -> Tuple[bytes, str]:
    """Load image from local file."""
    with open(image_source, 'rb') as f:
        data = f.read()
    mime = _infer_mime_from_pil(data)
    return data, mime


def _create_gemini_prompt(instructions: str, model_filename: str = "", swatch_filename: str = "", 
                        cad_filename: str = "", model_dimensions: Optional[Tuple[int, int]] = None) -> str:
    """Create a detailed prompt for Gemini image generation using the template."""
    try:
        # Load the prompt template
        prompt_template = SimpleLLMPrompt.from_file("src/core/prompts/gemini_image_generation.yaml")
        
        # Prepare context variables
        context_info = {
            "model_filename": model_filename or "model image",
            "swatch_filename": swatch_filename or "swatch image",
            "cad_filename": cad_filename or "No CAD design provided",
            "instructions": instructions or "No specific instructions provided",
            "model_dimensions": model_dimensions or (1024, 1024)  # Fallback dimensions
        }
        
        # Render the prompt template
        rendered_prompts = prompt_template.render(**context_info)
        
        # If we have both system and user prompts, combine them
        if isinstance(rendered_prompts, list) and len(rendered_prompts) == 2:
            return f"{rendered_prompts[0]}\n\n{rendered_prompts[1]}"
        else:
            return rendered_prompts
            
    except Exception as e:
        logging.warning(f"Failed to load Gemini prompt template, using fallback: {e}")
        return _get_fallback_gemini_prompt(instructions)


def _get_fallback_gemini_prompt(instructions: str) -> str:
    """Get fallback prompt for Gemini image generation when template is unavailable."""
    if not instructions:
        return (
            "Generate a photorealistic image of the person in the model image wearing a shirt "
            "with the fabric pattern from the swatch image applied to it. "
            "The person should be in the same pose and lighting as the model image, "
            "but wearing clothing with the swatch pattern. "
            "Ensure realistic fabric folds, texture, and proper fit. "
            "Make it look like a professional product photo."
        )
    
    return (
        f"Generate a photorealistic image based on these specific instructions: {instructions}. "
        "Use the person from the model image and apply the fabric pattern from the swatch image. "
        "The person should be in the same pose and lighting as the model image, "
        "but wearing clothing with the swatch pattern. "
        "Ensure realistic fabric folds, texture, and proper fit. "
        "Make it look like a professional product photo."
    )


def _build_gemini_contents(detailed_prompt: str, model_bytes: bytes, 
                          swatch_bytes: bytes, model_mime: str, swatch_mime: str,
                          cad_bytes: Optional[bytes] = None, cad_mime: Optional[str] = None) -> list:
    """Build the contents list for Gemini API request."""
    contents = [
        {"text": detailed_prompt},
        {"inline_data": {"mime_type": model_mime, "data": base64.b64encode(model_bytes).decode()}},
        {"inline_data": {"mime_type": swatch_mime, "data": base64.b64encode(swatch_bytes).decode()}},
    ]
    
    if cad_bytes and cad_mime:
        contents.append({"inline_data": {"mime_type": cad_mime, "data": base64.b64encode(cad_bytes).decode()}})
    
    return contents


def _extract_image_from_gemini_response(response: Any, logger: logging.Logger = None) -> Tuple[Optional[bytes], str]:
    """Extract image data from Gemini API response."""
    if logger:
        logger.info(f"Parsing response with type: {type(response)}")
    
    if not _has_candidates(response):
        _log_response_structure(response, logger)
        raise Exception("No candidates found in Gemini response")
    
    candidates = response.candidates
    if not candidates:
        raise Exception("Empty candidates list in Gemini response")
    
    content = _get_first_candidate_content(candidates[0])
    if not content:
        raise Exception("No content found in first candidate")
    
    parts = getattr(content, 'parts', [])
    if logger:
        logger.info(f"Found {len(parts)} parts in content")
    
    return _process_gemini_parts(parts, logger)


def _has_candidates(response: Any) -> bool:
    """Check if response has candidates attribute."""
    return hasattr(response, 'candidates') and response.candidates


def _log_response_structure(response: Any, logger: logging.Logger) -> None:
    """Log response structure for debugging."""
    if logger:
        logger.warning("No candidates attribute found in response")
        if hasattr(response, '__dict__'):
            logger.info(f"Response attributes: {list(response.__dict__.keys())}")


def _get_first_candidate_content(candidate: Any) -> Any:
    """Get content from first candidate."""
    return getattr(candidate, 'content', None)


def _process_gemini_parts(parts: list, logger: logging.Logger) -> Tuple[Optional[bytes], str]:
    """Process Gemini response parts to extract image data."""
    for i, part in enumerate(parts):
        image_bytes, image_mime = _process_gemini_part(part, i, logger)
        if image_bytes:
            return image_bytes, image_mime
    
    raise Exception("No image found in Gemini response parts")


def _process_gemini_part(part: Any, part_index: int, logger: logging.Logger = None) -> Tuple[Optional[bytes], str]:
    """Process a single part from Gemini response to extract image data."""
    if _has_inline_data(part):
        return _process_inline_data(part, part_index, logger)
    
    if _has_text(part):
        _log_text_part(part, part_index, logger)
    
    return None, 'image/jpeg'


def _has_inline_data(part: Any) -> bool:
    """Check if part has inline data."""
    return hasattr(part, 'inline_data') and part.inline_data


def _has_text(part: Any) -> bool:
    """Check if part has text."""
    return hasattr(part, 'text') and part.text


def _process_inline_data(part: Any, part_index: int, logger: logging.Logger) -> Tuple[Optional[bytes], str]:
    """Process inline data from Gemini response part."""
    inline_data = part.inline_data
    
    if not _has_data(inline_data):
        return None, 'image/jpeg'
    
    data = inline_data.data
    _log_data_info(data, part_index, logger)
    
    if isinstance(data, bytes):
        return _process_raw_image_bytes(data, inline_data, logger)
    elif isinstance(data, str):
        return _process_string_image_data(data, inline_data, logger)
    else:
        _log_unexpected_data_type(data, logger)
        return None, 'image/jpeg'


def _has_data(inline_data: Any) -> bool:
    """Check if inline data has data attribute."""
    return hasattr(inline_data, 'data') and inline_data.data


def _log_data_info(data: Any, part_index: int, logger: logging.Logger) -> None:
    """Log information about data in part."""
    if logger:
        logger.info(f"Found inline_data in part {part_index}")
        logger.info(f"Data type: {type(data)}")
        logger.info(f"Data length: {len(str(data))}")
        logger.info(f"Data preview: {str(data)[:100]}...")


def _log_text_part(part: Any, part_index: int, logger: logging.Logger) -> None:
    """Log text part information."""
    if logger:
        logger.info(f"Found text in part {part_index}: {part.text[:100]}...")


def _log_unexpected_data_type(data: Any, logger: logging.Logger) -> None:
    """Log unexpected data type warning."""
    if logger:
        logger.warning(f"Unexpected data type: {type(data)}")


def _process_raw_image_bytes(data: bytes, inline_data: Any, logger: logging.Logger = None) -> Tuple[Optional[bytes], str]:
    """Process raw bytes from Gemini response to extract image data."""
    if not _is_valid_image_size(data):
        _log_invalid_size(data, logger)
        return None, 'image/jpeg'
    
    if not _has_image_signature(data):
        _log_no_signature(logger)
        return None, 'image/jpeg'
    
    image_bytes = data
    image_mime = getattr(inline_data, 'mime_type', 'image/png')
    
    if logger:
        logger.info(f"Raw image data found, size: {len(image_bytes)} bytes")
    
    return image_bytes, image_mime


def _is_valid_image_size(data: bytes) -> bool:
    """Check if data size is valid for an image."""
    return len(data) > 1024


def _log_invalid_size(data: bytes, logger: logging.Logger) -> None:
    """Log warning about invalid data size."""
    if logger:
        logger.warning(f"Raw data too small ({len(data)} bytes)")


def _has_image_signature(data: bytes) -> bool:
    """Check if data has valid image signature."""
    signatures = [
        b'\xff\xd8\xff',  # JPEG
        b'\x89PNG\r\n\x1a\n',  # PNG
        b'RIFF',  # WebP
        b'GIF8'  # GIF
    ]
    
    return any(data.startswith(sig) for sig in signatures)


def _log_no_signature(logger: logging.Logger) -> None:
    """Log warning about missing image signature."""
    if logger:
        logger.warning("Raw data doesn't have image signature")


def _process_string_image_data(data: str, inline_data: Any, logger: logging.Logger = None) -> Tuple[Optional[bytes], str]:
    """Process string data from Gemini response to extract image data."""
    try:
        decoded_bytes = base64.b64decode(data)
        
        if not _is_valid_image_size(decoded_bytes):
            _log_decoded_invalid_size(decoded_bytes, logger)
            return None, 'image/jpeg'
        
        image_bytes = decoded_bytes
        image_mime = getattr(inline_data, 'mime_type', 'image/jpeg')
        
        if logger:
            logger.info(f"Base64 image data found, size: {len(image_bytes)} bytes")
        
        return image_bytes, image_mime
        
    except Exception as decode_error:
        _log_decode_error(decode_error, data, logger)
        return None, 'image/jpeg'


def _log_decoded_invalid_size(decoded_bytes: bytes, logger: logging.Logger) -> None:
    """Log warning about invalid decoded data size."""
    if logger:
        logger.warning(f"Base64 decoded data too small ({len(decoded_bytes)} bytes)")


def _log_decode_error(decode_error: Exception, data: str, logger: logging.Logger) -> None:
    """Log error during base64 decoding."""
    if logger:
        logger.warning(f"Failed to decode as base64: {str(decode_error)}")
        logger.warning(f"Data appears to be text: {data[:100]}...")


async def call_gemini_api(
    model_image: str, 
    swatch_image: str, 
    instructions: str = "", 
    timeout_minutes: int = 4,
    gemini_api_key: str = None,
    gemini_image_model: str = None,
    logger: logging.Logger = None,
    model_dimensions: Optional[Tuple[int, int]] = None,
    cad_design: Optional[bytes] = None,
    cad_mime: Optional[str] = None
) -> str:
    """Call Google Gemini Images API (Imagen) to merge model and swatch images."""
    _validate_gemini_api_key(gemini_api_key)
    genai, types = _import_gemini_client()
    
    try:
        model_bytes, model_mime = _load_image_bytes_and_mime(model_image)
        swatch_bytes, swatch_mime = _load_image_bytes_and_mime(swatch_image)
        
        # CAD design is already provided as bytes and mime type
        
        client = _create_gemini_client(genai, gemini_api_key)
        model_name = _get_gemini_model_name(gemini_image_model)
        
        detailed_prompt = _create_gemini_prompt(
            instructions, 
            os.path.basename(model_image), 
            os.path.basename(swatch_image),
            os.path.basename(cad_design) if cad_design else "",
            model_dimensions
        )
        
        # Build contents list with all images
        contents = [
            {"text": detailed_prompt},
            {"inline_data": {"mime_type": model_mime, "data": base64.b64encode(model_bytes).decode()}},
            {"inline_data": {"mime_type": swatch_mime, "data": base64.b64encode(swatch_bytes).decode()}}
        ]
        
        # Add CAD design if provided
        if cad_design and cad_mime:
            contents.append({
                "inline_data": {
                    "mime_type": cad_mime,
                    "data": base64.b64encode(cad_design).decode()
                }
            })
        
        cfg = _create_gemini_config(types, model_dimensions)
        
        if logger:
            logger.info(f"Calling Gemini API with model: {model_name}")
        
        response = await _execute_gemini_request(client, model_name, contents, cfg)
        
        if logger:
            logger.info(f"Gemini API call completed, response type: {type(response)}")
        
        image_bytes, image_mime = _extract_image_from_gemini_response(response, logger)
        
        if logger:
            logger.info(f"Successfully extracted image, size: {len(image_bytes)} bytes")
        
        return _create_data_url(image_bytes, image_mime)
        
    except Exception as e:
        if logger:
            logger.error(f"Gemini API call failed: {str(e)}")
        raise Exception(f"Gemini API call failed: {str(e)}")


def _create_gemini_client(genai: Any, gemini_api_key: str) -> Any:
    """Create Gemini client instance."""
    return genai.Client(api_key=gemini_api_key)  # type: ignore


def _get_gemini_model_name(gemini_image_model: str) -> str:
    """Get Gemini model name with fallback."""
    return gemini_image_model or "gemini-2.0-flash-preview-image-generation"


def _create_gemini_config(types: Any, model_dimensions: Optional[Tuple[int, int]] = None) -> Any:
    """Create Gemini configuration for content generation."""
    # Note: Current Gemini API version doesn't support custom image dimensions
    # We'll validate dimensions after generation instead
    return types.GenerateContentConfig(
        temperature=0.6,
        candidate_count=1
    )


async def _execute_gemini_request(client: Any, model_name: str, contents: list, cfg: Any) -> Any:
    """Execute Gemini API request."""
    return client.models.generate_content(  # type: ignore
        model=model_name,
        contents=contents,
        config=cfg,
    )


def _create_data_url(image_bytes: bytes, image_mime: str) -> str:
    """Create data URL from image bytes."""
    img_b64 = base64.b64encode(image_bytes).decode()
    return f"data:{image_mime};base64,{img_b64}"


async def download_image(image_url: str, output_path: str) -> None:
    """Download or decode image to local file."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    if image_url.startswith("data:image/"):
        await _decode_data_url(image_url, output_path)
    else:
        await _download_http_image(image_url, output_path)


async def _decode_data_url(image_url: str, output_path: str) -> None:
    """Decode data URL and save to file."""
    try:
        header, b64_data = image_url.split(",", 1)
        decoded = base64.b64decode(b64_data)
        with open(output_path, 'wb') as f:
            f.write(decoded)
    except Exception as e:
        raise Exception(f"Failed to decode data URL: {str(e)}")


async def _download_http_image(image_url: str, output_path: str) -> None:
    """Download image from HTTP URL."""
    try:
        await _download_verified_image(image_url, output_path)
    except Exception as ssl_error:
        await _download_unverified_image(image_url, output_path, ssl_error)


async def _download_verified_image(image_url: str, output_path: str) -> None:
    """Download image with SSL verification."""
    response = requests.get(image_url, verify=True)
    response.raise_for_status()
    _save_response_to_file(response, output_path)


async def _download_unverified_image(image_url: str, output_path: str, ssl_error: Exception) -> None:
    """Download image without SSL verification."""
    try:
        logging.warning(f"SSL verification failed for {image_url}, retrying without SSL verification: {str(ssl_error)}")
        response = requests.get(image_url, verify=False)
        response.raise_for_status()
        _save_response_to_file(response, output_path)
    except Exception as fallback_error:
        raise Exception(f"Failed to download image from {image_url} with and without SSL verification: {str(ssl_error)} -> {str(fallback_error)}")


def _save_response_to_file(response: requests.Response, output_path: str) -> None:
    """Save response content to file."""
    with open(output_path, 'wb') as f:
        f.write(response.content)


def extract_garment_type(instructions: str) -> str:
    """Extract garment type from instructions text, with fallback to default."""
    if not instructions:
        return "shirt"
    
    instructions_lower = instructions.lower()
    garment_types = _get_garment_type_mapping()
    
    for keyword, garment_type in garment_types.items():
        if keyword in instructions_lower:
            return garment_type
    
    return "shirt"


def _get_garment_type_mapping() -> Dict[str, str]:
    """Get mapping of keywords to garment types."""
    return {
        "polo": "polo shirt",
        "t-shirt": "t-shirt",
        "tshirt": "t-shirt",
        "dress": "dress",
        "blouse": "blouse",
        "jacket": "jacket",
        "sweater": "sweater",
        "shirt": "shirt",
        "skirt": "skirt"
    }


def predict_processing_time(quantity: int, historical_timings: list) -> int:
    """Predict processing time for a batch of images based on historical data."""
    if not historical_timings:
        return _get_fallback_estimate(quantity)
    
    per_image = _calculate_per_image_time(historical_timings)
    return int(round(per_image * quantity + 2))


def _get_fallback_estimate(quantity: int) -> int:
    """Get fallback processing time estimate."""
    return quantity * 3


def _calculate_per_image_time(historical_timings: list) -> float:
    """Calculate per-image processing time from historical data."""
    timings_sorted = sorted(historical_timings)
    idx = int(0.9 * len(timings_sorted))
    return timings_sorted[min(idx, len(timings_sorted) - 1)]