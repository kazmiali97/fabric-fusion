# Testing the Fabric Fusion Web Application

Here's how to launch and test the web application locally:

## 🚀 **Quick Launch Steps**

### 1. **Start the Web Application**
```bash
# Navigate to the project directory
cd /Users/dave01/dev_root/dev_local/fabric_fusion_dtf_v0_gen

# Launch the web app (this sets up everything automatically)
uv run python run_web_app.py
```

You should see output like:
```
Starting Fabric Fusion Web Application...
Project root: /Users/dave01/dev_root/dev_local/fabric_fusion_dtf_v0_gen
Log directory: /Users/dave01/dev_root/dev_local/fabric_fusion_dtf_v0_gen/volatile/logs
Access the application at: http://localhost:5000

 * Running on all addresses (0.0.0.0)
 * Running on http://127.0.0.1:5000
 * Running on http://[::1]:5000
```

### 2. **Open Your Browser**
Navigate to: **http://localhost:5000**

## 🧪 **Complete User Test Walkthrough**

### **Step 1: Login**
- You'll see the login page
- **Option A (Quick Admin Login)**: Set environment variable and use instant login:
  ```bash
  export UNSECURED_LOGIN_EMAIL=admin@example.com
  # Then use admin@example.com to login with admin privileges instantly
  ```
- **Option B (Regular Login)**: Enter any email address (e.g., `test@example.com`)
- Click "Login" - this creates a user account automatically

### **Step 2: Dashboard Overview**
- You'll see the main dashboard with statistics (all zeros initially)
- Notice the navigation: Dashboard, New Batch, History
- The "Recent Batch Jobs" section will be empty initially

### **Step 3: Create Your First Batch (Testing Mode)**

**Option A: Quick Test with Fake Images**
1. Click "New Batch" in the navigation
2. Fill in batch name: `Test Batch 1`
3. For Model Image: Use the existing test file
   ```bash
   # First, create a test image file that triggers test mode
   echo "fake model data" > tests/test_images/fake_model.jpg
   ```
   Upload `tests/test_images/fake_model.jpg`

4. For Swatch Image: Upload `tests/test_images/swatch.jpg`
5. Instructions: `Apply pattern to shirt`
6. Initial Attempts: `3`
7. Click "Create Batch Job"

**Option B: Test with Real Images**
1. Prepare some test images:
   - A photo of a person wearing clothing (model image)
   - A fabric pattern/swatch image
2. Upload both images in the form
3. Fill out the instructions and create the batch

### **Step 4: Monitor Processing**
- You'll be redirected to the Results page
- Watch the status change from "Pending" → "Running" → "Completed"/"Failed"
- The page auto-refreshes every 3 seconds

### **Step 5: Review Results**
- Generated images appear in the gallery
- Click on images for lightbox view
- Test the favorite button (heart icon)
- Try the download options
- Test "Generate More" dropdown if batch completed

### **Step 6: Test Other Features**
- Go back to Dashboard - see updated statistics
- Visit History page - see your batch job listed
- Create another batch to test multiple jobs

## 🔧 **Troubleshooting Common Issues**

### **If the app won't start:**
```bash
# Check if dependencies are installed
uv run python test_web_app.py

# If Flask isn't found:
uv add flask werkzeug jinja2

# If LOG_DIR errors:
export LOG_DIR=/tmp
```

### **If MCP server communication fails:**
```bash
# Test MCP server separately
python run_mcp_server.py
# In another terminal:
python mcp_client.py merge_swatch --help
```

### **If file uploads fail:**
```bash
# Ensure directories exist
mkdir -p volatile/uploads volatile/output volatile/logs
chmod 755 volatile/uploads volatile/output volatile/logs
```

## 🎯 **What to Test Specifically**

### **UI/UX Testing:**
- [ ] Login flow works smoothly
- [ ] Navigation between pages is intuitive
- [ ] File upload provides clear feedback
- [ ] Images display correctly in gallery
- [ ] Lightbox opens and closes properly
- [ ] Responsive design works on different screen sizes

### **Functionality Testing:**
- [ ] Batch creation with various image types
- [ ] Real-time status updates
- [ ] Favorite/unfavorite images
- [ ] Download individual images
- [ ] Generate more images for completed batches
- [ ] Retry failed batches
- [ ] Statistics update correctly

### **Error Handling:**
- [ ] Upload non-image files (should show error)
- [ ] Upload oversized files (16MB+ should fail)
- [ ] Create batch without required fields
- [ ] Access non-existent batch ID

### **Performance Testing:**
- [ ] Multiple batches running simultaneously
- [ ] Large images (close to 16MB limit)
- [ ] Many generated images in gallery
- [ ] Long-running processing jobs

## 📊 **Test Data Suggestions**

Create these test files for thorough testing:

```bash
# Create test images directory
mkdir -p test_data

# For testing mode (instant processing):
cp tests/test_images/fake_model.jpg test_data/
cp tests/test_images/swatch.jpg test_data/

# Download some real test images for full testing:
# - Model photos (people wearing clothes)
# - Fabric swatches or patterns
# - Various formats: JPG, PNG, WEBP
```

## 🚦 **Expected Behavior**

### **Test Mode (fake_ images):**
- Processing completes instantly
- Model image is copied as output
- Good for testing UI flow without API costs

### **Real Mode:**
- Processing takes longer (depends on MCP server implementation)
- Actual AI-generated images produced
- Tests the complete pipeline

The web application should feel responsive and professional, matching the original prototype's user experience while providing real functionality through the MCP server integration.