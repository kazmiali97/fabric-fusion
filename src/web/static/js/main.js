
// Escape user-supplied values before interpolating them into innerHTML template
// literals. Prevents stored XSS from DB-backed fields (tag/model/swatch names,
// filenames, etc.). Safe in both text and quoted-attribute contexts. Defined as a
// global so inline template scripts (loaded after main.js) can use it too.
function escapeHtml(value) {
    if (value === null || value === undefined) {
        return '';
    }
    return String(value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}
window.escapeHtml = escapeHtml;

// Email validation utility functions
const EmailValidator = {
    emailRegex: /^[^\s@]+@[^\s@]+\.[^\s@]+$/,
    
    validate(email) {
        const trimmedEmail = email.trim();
        
        if (!trimmedEmail) {
            return { isValid: false, message: 'Email is required' };
        }
        
        if (!this.emailRegex.test(trimmedEmail)) {
            return { isValid: false, message: 'Please enter a valid email address' };
        }
        
        if (trimmedEmail.length > 254) {
            return { isValid: false, message: 'Email address is too long' };
        }
        
        const parts = trimmedEmail.split('@');
        if (parts[1].length < 2 || !parts[1].includes('.')) {
            return { isValid: false, message: 'Please enter a valid domain' };
        }
        
        return { isValid: true, message: '' };
    },
    
    applyValidationState(input, isValid, errorElement = null) {
        input.classList.remove('border-red-500', 'border-green-500', 'border-slate-300');
        input.classList.add(isValid ? 'border-green-500' : 'border-red-500');
        
        if (errorElement) {
            errorElement.classList.toggle('hidden', isValid);
        }
    },
    
    showError(errorElement, message) {
        if (errorElement) {
            errorElement.textContent = message;
            errorElement.classList.remove('hidden');
        }
    },
    
    clearError(input, errorElement = null) {
        input.classList.remove('border-red-500', 'border-green-500');
        input.classList.add('border-slate-300');
        if (errorElement) {
            errorElement.classList.add('hidden');
        }
    }
};

// Form validation handler
const FormValidator = {
    validateForm(formId, emailFieldId, errorElementId = null) {
        const form = document.getElementById(formId);
        const emailInput = document.getElementById(emailFieldId);
        const errorElement = errorElementId ? document.getElementById(errorElementId) : null;
        
        if (!form || !emailInput) {
            console.warn(`Form validation failed: form ${formId} or email field ${emailFieldId} not found`);
            return false;
        }
        
        const validation = EmailValidator.validate(emailInput.value);
        
        if (!validation.isValid) {
            EmailValidator.applyValidationState(emailInput, false, errorElement);
            EmailValidator.showError(errorElement, validation.message);
            emailInput.focus();
            return false;
        }
        
        EmailValidator.applyValidationState(emailInput, true, errorElement);
        return true;
    },
    
    setupFormValidation(formId, emailFieldId, errorElementId = null) {
        const form = document.getElementById(formId);
        const emailInput = document.getElementById(emailFieldId);
        const errorElement = errorElementId ? document.getElementById(errorElementId) : null;
        
        if (!form || !emailInput) return;
        
        form.addEventListener('submit', (e) => {
            if (!this.validateForm(formId, emailFieldId, errorElementId)) {
                e.preventDefault();
            }
        });
        
        emailInput.addEventListener('blur', () => {
            const validation = EmailValidator.validate(emailInput.value);
            EmailValidator.applyValidationState(emailInput, validation.isValid, errorElement);
            if (!validation.isValid) {
                EmailValidator.showError(errorElement, validation.message);
            }
        });
        
        emailInput.addEventListener('focus', () => {
            EmailValidator.clearError(emailInput, errorElement);
        });
    }
};

// New Batch Form Validation
const NewBatchValidator = {
    validators: {
        batchName: {
            validate: (input) => {
                const value = input.value.trim();
                if (!value) return { isValid: false, message: 'Batch name is required' };
                if (value.length < 3) return { isValid: false, message: 'Batch name must be at least 3 characters long' };
                if (value.length > 100) return { isValid: false, message: 'Batch name must be less than 100 characters' };
                return { isValid: true, message: '' };
            }
        },
        modelUpload: {
            validate: (input) => {
                const file = input.files[0];
                if (!file) return { isValid: false, message: 'Model image is required' };
                if (!file.type.startsWith('image/')) return { isValid: false, message: 'Please select a valid image file' };
                if (file.size > 10 * 1024 * 1024) return { isValid: false, message: 'Image file size must be less than 10MB' };
                return { isValid: true, message: '' };
            }
        },
        swatchUpload: {
            validate: (input) => {
                const file = input.files[0];
                if (!file) return { isValid: false, message: 'Swatch image is required' };
                if (!file.type.startsWith('image/')) return { isValid: false, message: 'Please select a valid image file' };
                if (file.size > 10 * 1024 * 1024) return { isValid: false, message: 'Image file size must be less than 10MB' };
                return { isValid: true, message: '' };
            }
        },
        cadUpload: {
            validate: (input) => {
                const file = input.files[0];
                if (!file) return { isValid: true, message: '' }; // CAD file is optional
                
                // Check if it's an image file
                if (file.type.startsWith('image/')) {
                    if (file.size > 10 * 1024 * 1024) {
                        return { isValid: false, message: 'Image file size must be less than 10MB' };
                    }
                    return { isValid: true, message: '' };
                }
                
                // If not an image, check for allowed CAD formats
                const allowedTypes = ['.ai', '.eps', '.svg', '.pdf'];
                const fileExt = '.' + file.name.split('.').pop().toLowerCase();
                if (!allowedTypes.includes(fileExt)) {
                    return { isValid: false, message: 'Please select a valid image or CAD file (Images, AI, EPS, SVG, PDF)' };
                }
                if (file.size > 10 * 1024 * 1024) {
                    return { isValid: false, message: 'File size must be less than 10MB' };
                }
                return { isValid: true, message: '' };
            }
        },
        garmentInstructions: {
            validate: (input) => {
                const value = input.value.trim();
                if (!value) return { isValid: false, message: 'Garment instructions are required' };
                if (value.length < 10) return { isValid: false, message: 'Garment instructions must be at least 10 characters long' };
                if (value.length > 1000) return { isValid: false, message: 'Garment instructions must be less than 1000 characters' };
                return { isValid: true, message: '' };
            }
        },
        initialAttempts: {
            validate: (input) => {
                const value = parseInt(input.value);
                const min = parseInt(input.min);
                const max = parseInt(input.max);
                if (isNaN(value)) return { isValid: false, message: 'Please enter a valid number' };
                if (value < min) return { isValid: false, message: `Initial attempts must be at least ${min}` };
                if (value > max) return { isValid: false, message: `Initial attempts must be no more than ${max}` };
                return { isValid: true, message: '' };
            }
        }
    },
    
    applyValidationState(input, isValid, errorElement = null) {
        input.classList.remove('border-red-500', 'border-green-500', 'border-slate-300');
        input.classList.add(isValid ? 'border-green-500' : 'border-red-500');
        
        if (errorElement) {
            errorElement.classList.toggle('hidden', isValid);
        }
    },
    
    showError(errorElement, message) {
        if (errorElement) {
            errorElement.textContent = message;
            errorElement.classList.remove('hidden');
        }
    },
    
    clearError(input, errorElement = null) {
        input.classList.remove('border-red-500', 'border-green-500');
        input.classList.add('border-slate-300');
        if (errorElement) {
            errorElement.classList.add('hidden');
        }
    },
    
    validateForm() {
        let isValid = true;
        
        Object.entries(this.validators).forEach(([fieldName, validator]) => {
            const input = document.getElementById(fieldName === 'modelUpload' ? 'model-upload' : 
                                               fieldName === 'swatchUpload' ? 'swatch-upload' : fieldName);
            const errorElement = document.getElementById(fieldName === 'modelUpload' ? 'modelUploadError' :
                                                      fieldName === 'swatchUpload' ? 'swatchUploadError' :
                                                      fieldName === 'batchName' ? 'batchNameError' :
                                                      fieldName === 'garmentInstructions' ? 'garmentInstructionsError' :
                                                      fieldName === 'initialAttempts' ? 'initialAttemptsError' : '');
            
            if (input && errorElement) {
                const validation = validator.validate(input);
                this.applyValidationState(input, validation.isValid, errorElement);
                if (!validation.isValid) {
                    this.showError(errorElement, validation.message);
                    isValid = false;
                }
            }
        });
        
        return isValid;
    },
    
    setupValidation() {
        const form = document.getElementById('new-batch-form');
        if (!form) return;
        
        Object.entries(this.validators).forEach(([fieldName, validator]) => {
            const input = document.getElementById(fieldName === 'modelUpload' ? 'model-upload' : 
                                               fieldName === 'swatchUpload' ? 'swatch-upload' : fieldName);
            const errorElement = document.getElementById(fieldName === 'modelUpload' ? 'modelUploadError' :
                                                      fieldName === 'swatchUpload' ? 'swatchUploadError' :
                                                      fieldName === 'batchName' ? 'batchNameError' :
                                                      fieldName === 'garmentInstructions' ? 'garmentInstructionsError' :
                                                      fieldName === 'initialAttempts' ? 'initialAttemptsError' : '');
            
            if (input && errorElement) {
                const eventType = fieldName.includes('Upload') ? 'change' : 'blur';
                input.addEventListener(eventType, () => {
                    const validation = validator.validate(input);
                    this.applyValidationState(input, validation.isValid, errorElement);
                    if (!validation.isValid) {
                        this.showError(errorElement, validation.message);
                    }
                });
                
                if (!fieldName.includes('Upload')) {
                    input.addEventListener('focus', () => {
                        this.clearError(input, errorElement);
                    });
                }
            }
        });
        
        form.addEventListener('submit', (e) => {
            if (!this.validateForm()) {
                e.preventDefault();
                const formError = document.getElementById('form-error');
                if (formError) {
                    formError.textContent = 'Please fix the errors above before submitting.';
                    formError.classList.remove('hidden');
                }
            }
        });
    }
};

// Status badge helper
const StatusBadge = {
    getStatusBadge(status, progress = null) {
        const baseClasses = 'px-3 py-1 text-sm font-semibold rounded-full flex items-center space-x-2';
        const statusConfig = {
            pending: { bg: 'bg-yellow-100', text: 'text-yellow-800', icon: 'fa-spinner animate-pulse', label: 'Pending' },
            running: { bg: 'bg-blue-100', text: 'text-blue-800', icon: 'fa-spinner animate-spin', label: 'Running' },
            completed: { bg: 'bg-green-100', text: 'text-green-800', icon: 'fa-check-circle', label: 'Completed' },
            failed: { bg: 'bg-red-100', text: 'text-red-800', icon: 'fa-exclamation-triangle', label: 'Failed' }
        };
        
        const config = statusConfig[status];
        if (!config) return '';
        
        const progressText = status === 'running' && progress !== null ? ` (${progress}%)` : '';
        return `<span class="${baseClasses} ${config.bg} ${config.text}"><i class="fa-solid ${config.icon}"></i><span>${config.label}${progressText}</span></span>`;
    }
};

// Utility functions
const Utils = {
    showError(message) {
        // Try to use showToast if available, otherwise use alert
        if (typeof showToast === 'function') {
            showToast(message, 'error');
        } else {
            alert('Error: ' + message);
        }
    },
    
    showSuccess(message) {
        // Try to use showToast if available, otherwise use alert
        if (typeof showToast === 'function') {
            showToast(message, 'success');
        } else {
            alert('Success: ' + message);
        }
    }
};

// Lightbox functionality
const Lightbox = {
    init() {
        const lightbox = document.getElementById('lightbox');
        const lightboxImage = document.getElementById('lightbox-image');
        
        if (!lightbox || !lightboxImage) return;
        
        document.addEventListener('click', (e) => {
            if (e.target.classList.contains('lightbox-trigger')) {
                lightboxImage.src = e.target.src;
                lightbox.classList.add('show');
            }
            
            if (e.target.id === 'lightbox-close' || e.target.id === 'lightbox') {
                lightbox.classList.remove('show');
            }
        });
    }
};

// Dropdown functionality
const Dropdown = {
    init() {
        document.addEventListener('click', (e) => {
            const dropdownButton = e.target.closest('.dropdown button');
            if (dropdownButton) {
                e.preventDefault();
                e.stopPropagation();
                
                const dropdown = dropdownButton.closest('.dropdown');
                const menu = dropdown.querySelector('.dropdown-menu');
                
                document.querySelectorAll('.dropdown-menu.show').forEach(openMenu => {
                    if (openMenu !== menu) {
                        openMenu.classList.remove('show');
                    }
                });
                
                menu.classList.toggle('show');
            }
            
            if (!e.target.closest('.dropdown')) {
                document.querySelectorAll('.dropdown-menu.show').forEach(menu => {
                    menu.classList.remove('show');
                });
            }
        });
    }
};

// CSV Download functionality
const CSVDownload = {
    init() {
        const downloadBtn = document.getElementById('download-csv-btn');
        const startDateInput = document.getElementById('start-date');
        const endDateInput = document.getElementById('end-date');
        
        if (!downloadBtn || !startDateInput || !endDateInput) return;
        
        downloadBtn.addEventListener('click', async () => {
            const startDate = startDateInput.value;
            const endDate = endDateInput.value;
            
            if (!startDate || !endDate) {
                Utils.showError('Please select both start and end dates.');
                return;
            }
            
            if (new Date(startDate) > new Date(endDate)) {
                Utils.showError('Start date must be before end date.');
                return;
            }
            
            // Show loading state
            const originalText = downloadBtn.innerHTML;
            downloadBtn.innerHTML = '<i class="fa-solid fa-spinner animate-spin mr-2"></i>Generating CSV...';
            downloadBtn.disabled = true;
            
            try {
                const params = new URLSearchParams({
                    start_date: startDate,
                    end_date: endDate
                });
                
                const response = await fetch(`/export-history?${params.toString()}`);
                
                if (!response.ok) {
                    throw new Error(`HTTP error! status: ${response.status}`);
                }
                
                // Get the filename from the Content-Disposition header
                const contentDisposition = response.headers.get('Content-Disposition');
                let filename = 'fabric_fusion_history.csv';
                if (contentDisposition) {
                    const filenameMatch = contentDisposition.match(/filename="(.+)"/);
                    if (filenameMatch) {
                        filename = filenameMatch[1];
                    }
                }
                
                // Create blob and download
                const blob = await response.blob();
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = filename;
                document.body.appendChild(a);
                a.click();
                window.URL.revokeObjectURL(url);
                document.body.removeChild(a);
                
                // Show success message with count info
                const contentLength = response.headers.get('Content-Length');
                if (contentLength && parseInt(contentLength) < 100) {
                    // Small file might indicate no data
                    Utils.showSuccess('CSV downloaded successfully! (No data found for selected dates)');
                } else {
                    Utils.showSuccess('CSV downloaded successfully!');
                }
                
            } catch (error) {
                console.error('Error downloading CSV:', error);
                Utils.showError('Failed to download CSV. Please try again.');
            } finally {
                // Restore button state
                downloadBtn.innerHTML = originalText;
                downloadBtn.disabled = false;
            }
        });
    }
};

// Job Status Management
const JobStatusManager = {
    refreshInterval: null,
    
    async refreshJobStatuses() {
        const jobElements = document.querySelectorAll('[data-job-id]');
        
        if (jobElements.length === 0) return;
        
        const promises = Array.from(jobElements).map(async (element) => {
            const jobId = element.getAttribute('data-job-id');
            if (!jobId) return;
            
            try {
                const response = await fetch(`/api/batch/${jobId}/status`);
                if (response.ok) {
                    const job = await response.json();
                    this.updateJobStatusDisplay(element, job);
                }
            } catch (error) {
                console.error(`Error refreshing job ${jobId} status:`, error);
            }
        });
        
        await Promise.all(promises);
    },
    
    updateJobStatusDisplay(element, job) {
        const statusBadge = element.querySelector('.status-badge');
        if (!statusBadge) return;
        
        statusBadge.innerHTML = StatusBadge.getStatusBadge(job.status, job.progress);
    },
    
    startAutoRefresh() {
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
        }
        
        this.refreshInterval = setInterval(() => {
            this.refreshJobStatuses();
        }, 5000);
    },
    
    stopAutoRefresh() {
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
            this.refreshInterval = null;
        }
    },
    
    init() {
        if (document.querySelectorAll('[data-job-id]').length > 0) {
            this.startAutoRefresh();
            
            document.addEventListener('visibilitychange', () => {
                if (document.hidden) {
                    this.stopAutoRefresh();
                } else {
                    this.startAutoRefresh();
                }
            });
        }
    }
};

// Batch Management
const BatchManager = {
    refreshInterval: null,
    
    async refreshJobStatus(batchId) {
        try {
            const response = await fetch(`/api/batch/${batchId}/status`);
            if (response.ok) {
                const job = await response.json();
                
                const statusBadge = document.getElementById('status-badge');
                if (statusBadge) {
                    statusBadge.innerHTML = StatusBadge.getStatusBadge(job.status, job.progress);
                }
                
                // Update loader if it exists
                const loader = document.getElementById('generate-more-loader');
                if (loader) {
                    this.updateGenerateMoreLoader(job.progress || 0, `Processing... ${job.progress || 0}%`);
                    
                    // Update images grid even while processing to show new images as they're added
                    if (job.generated_images && job.generated_images.length > 0) {
                        this.updateImagesGrid(job.generated_images);
                    }
                }
                
                if (job.status === 'completed') {
                    this.updateImagesGrid(job.generated_images);
                    this.stopAutoRefresh();
                    this.hideGenerateMoreLoader();
                    
                    // Show success message
                    const existingCount = job.generated_images ? job.generated_images.length : 0;
                    Utils.showSuccess(`Successfully generated additional images! Total: ${existingCount} images`);
                } else if (job.status === 'failed') {
                    this.stopAutoRefresh();
                    this.hideGenerateMoreLoader();
                    Utils.showError('Failed to generate additional images. Please try again.');
                }
                
                const totalImagesElement = document.getElementById('total-images');
                if (totalImagesElement) {
                    totalImagesElement.textContent = job.generated_images ? job.generated_images.length : 0;
                }
            }
        } catch (error) {
            console.error('Error refreshing job status:', error);
        }
    },
    
    updateImagesGrid(images) {
        const grid = document.getElementById('images-grid');
        if (!grid) return;
        
        if (images.length === 0) {
            grid.innerHTML = '<div class="col-span-full text-center p-8 text-slate-500"><p>No images generated yet.</p></div>';
            return;
        }
        
        const imagesHtml = images.map(image => {
            // Create critique score badge
            let critiqueBadge = '';
            if (image.critique_score !== null && image.critique_score !== undefined) {
                if (image.critique_score < 6) {
                    // Low score warning
                    critiqueBadge = `
                        <div class="absolute top-2 right-2">
                            <div class="bg-red-500 text-white px-2 py-1 rounded-full text-xs font-bold flex items-center space-x-1" 
                                 title="Low Quality Score: ${image.critique_score}/10 - Needs Review">
                                <i class="fa-solid fa-exclamation-triangle"></i>
                                <span>${image.critique_score.toFixed(1)}</span>
                            </div>
                        </div>
                    `;
                } else {
                    // Good score
                    critiqueBadge = `
                        <div class="absolute top-2 right-2">
                            <div class="bg-green-500 text-white px-2 py-1 rounded-full text-xs font-bold" 
                                 title="Quality Score: ${image.critique_score}/10">
                                ${image.critique_score.toFixed(1)}
                            </div>
                        </div>
                    `;
                }
            }
            
            return `
                <div class="relative bg-white rounded-lg shadow-sm group" data-image-id="${image.id}">
                    <img src="${escapeHtml(image.url)}" alt="Generated Image"
                         class="w-full h-auto object-cover rounded-t-lg cursor-pointer lightbox-trigger">
                    
                    ${critiqueBadge}
                    
                    <div class="p-2 flex justify-between items-center">
                        <div class="flex items-center space-x-2">
                            <button class="favorite-btn text-slate-400 hover:text-red-500 transition-colors ${image.is_favorite ? 'text-red-500' : ''}" 
                                    data-image-id="${image.id}">
                                <i class="${image.is_favorite ? 'fa-solid' : 'fa-regular'} fa-heart"></i>
                            </button>
                            ${image.quality_check ? '<span title="Quality Check"><i class="fa-solid fa-question-circle text-red-500"></i></span>' : ''}
                        </div>
                        <div class="flex space-x-2">
                            <a href="/api/batch/${this.batchId}/download-image/${image.id}" class="text-slate-400 hover:text-indigo-600">
                                <i class="fa-solid fa-download"></i>
                            </a>
                            <a href="${escapeHtml(image.url)}" target="_blank" class="text-slate-400 hover:text-indigo-600">
                                <i class="fa-solid fa-external-link-alt"></i>
                            </a>
                        </div>
                    </div>
                </div>
            `;
        }).join('');
        
        grid.innerHTML = imagesHtml;
    },
    
    async toggleFavorite(imageId) {
        try {
            const response = await fetch(`/api/batch/${this.batchId}/toggle-favorite`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ image_id: imageId })
            });
            
            if (response.ok) {
                const result = await response.json();
                if (result.success) {
                    const favoriteBtn = document.querySelector(`[data-image-id="${imageId}"] .favorite-btn`);
                    const icon = favoriteBtn.querySelector('i');
                    
                    if (icon.classList.contains('fa-regular')) {
                        icon.classList.remove('fa-regular');
                        icon.classList.add('fa-solid');
                        favoriteBtn.classList.add('text-red-500');
                    } else {
                        icon.classList.remove('fa-solid');
                        icon.classList.add('fa-regular');
                        favoriteBtn.classList.remove('text-red-500');
                    }
                }
            }
        } catch (error) {
            console.error('Error toggling favorite:', error);
        }
    },
    
    async retryJob() {
        try {
            const response = await fetch(`/api/batch/${this.batchId}/retry`, { method: 'POST' });
            if (response.ok) {
                location.reload();
            }
        } catch (error) {
            console.error('Error retrying job:', error);
        }
    },
    
    async generateMore(count) {
        try {
            // Show loading overlay
            this.showGenerateMoreLoader(count);
            
            const response = await fetch(`/api/batch/${this.batchId}/generate-more`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ quantity: count })
            });
            
            if (response.ok) {
                // Start auto-refresh to monitor progress
                this.startAutoRefresh();
                
                // Immediately refresh the job status to get updated quantity
                await this.refreshJobStatus(this.batchId);
                
                // If we're on the review results page, also refresh the total images display
                const totalImagesElement = document.getElementById('total-images');
                if (totalImagesElement) {
                    // Get the current job data to update the display
                    try {
                        const statusResponse = await fetch(`/api/batch/${this.batchId}/status`);
                        if (statusResponse.ok) {
                            const job = await statusResponse.json();
                            totalImagesElement.textContent = job.generated_images.length;
                        }
                    } catch (error) {
                        console.error('Error refreshing job status:', error);
                    }
                }
            } else {
                const errorData = await response.json();
                this.hideGenerateMoreLoader();
                Utils.showError(errorData.error || 'Failed to start generating more images');
            }
        } catch (error) {
            console.error('Error generating more images:', error);
            this.hideGenerateMoreLoader();
            Utils.showError('Error generating more images. Please try again.');
        }
    },
    
    showGenerateMoreLoader(count) {
        // Remove any existing loader
        this.hideGenerateMoreLoader();
        
        // Create loading overlay
        const loader = document.createElement('div');
        loader.id = 'generate-more-loader';
        loader.className = 'fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50';
        loader.innerHTML = `
            <div class="bg-white rounded-lg shadow-xl p-8 max-w-md mx-4 text-center">
                <div class="mb-4">
                    <i class="fa-solid fa-spinner fa-spin text-4xl text-indigo-600"></i>
                </div>
                <h3 class="text-xl font-bold text-slate-900 mb-2">Generating ${count} More Image${count > 1 ? 's' : ''}</h3>
                <p class="text-slate-600 mb-4">Please wait while we generate your additional images...</p>
                <div class="w-full bg-slate-200 rounded-full h-2">
                    <div id="generate-more-progress" class="bg-indigo-600 h-2 rounded-full transition-all duration-300" style="width: 0%"></div>
                </div>
                <p class="text-sm text-slate-500 mt-4" id="generate-more-status">Starting generation...</p>
            </div>
        `;
        document.body.appendChild(loader);
    },
    
    hideGenerateMoreLoader() {
        const loader = document.getElementById('generate-more-loader');
        if (loader) {
            loader.remove();
        }
    },
    
    updateGenerateMoreLoader(progress, status) {
        const progressBar = document.getElementById('generate-more-progress');
        const statusText = document.getElementById('generate-more-status');
        
        if (progressBar) {
            progressBar.style.width = `${progress}%`;
        }
        
        if (statusText && status) {
            statusText.textContent = status;
        }
    },
    
    async downloadFavorites() {
        try {
            const response = await fetch(`/api/batch/${this.batchId}/download-favorites`);
            if (response.ok) {
                const blob = await response.blob();
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `favorites-${this.batchId}.zip`;
                document.body.appendChild(a);
                a.click();
                window.URL.revokeObjectURL(url);
                document.body.removeChild(a);
            }
        } catch (error) {
            console.error('Error downloading favorites:', error);
        }
    },
    
    async downloadAll() {
        try {
            const response = await fetch(`/api/batch/${this.batchId}/download-all`);
            if (response.ok) {
                const blob = await response.blob();
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `all-images-${this.batchId}.zip`;
                document.body.appendChild(a);
                a.click();
                window.URL.revokeObjectURL(url);
                document.body.removeChild(a);
            }
        } catch (error) {
            console.error('Error downloading all images:', error);
        }
    },
    
    startAutoRefresh() {
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
        }
        this.refreshInterval = setInterval(() => this.refreshJobStatus(this.batchId), 3000);
    },
    
    stopAutoRefresh() {
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
            this.refreshInterval = null;
        }
    },
    
    init(batchId) {
        this.batchId = batchId;
        
        if (batchId && (this.currentStatus === 'pending' || this.currentStatus === 'running')) {
            this.startAutoRefresh();
        }
        
        document.addEventListener('visibilitychange', () => {
            if (document.hidden) {
                this.stopAutoRefresh();
            } else if (this.currentStatus === 'pending' || this.currentStatus === 'running') {
                this.startAutoRefresh();
            }
        });
        
        // Event handlers
        document.addEventListener('click', (e) => {
            if (e.target.closest('.favorite-btn')) {
                const imageId = e.target.closest('.favorite-btn').getAttribute('data-image-id');
                this.toggleFavorite(imageId);
            }
            
            if (e.target.id === 'retry-batch-btn') {
                this.retryJob();
            }
            
            if (e.target.classList.contains('generate-more-option')) {
                const count = parseInt(e.target.getAttribute('data-count'));
                this.generateMore(count);
            }
            
            if (e.target.id === 'download-favorites-btn') {
                e.preventDefault();
                this.downloadFavorites();
            }
            
            if (e.target.id === 'download-all-btn') {
                e.preventDefault();
                this.downloadAll();
            }
        });
    }
};

// User Management
const UserManager = {
    init() {
        const addUserBtn = document.getElementById('add-user-btn');
        const addUserModal = document.getElementById('add-user-modal');
        const editUserModal = document.getElementById('user-edit-modal');
        const addUserForm = document.getElementById('add-user-form');
        const editUserForm = document.getElementById('edit-user-form');
        
        if (addUserBtn && addUserModal) {
            addUserBtn.addEventListener('click', () => {
                addUserModal.classList.remove('hidden');
            });
            
            const cancelAddBtn = document.getElementById('cancel-add-user-btn');
            if (cancelAddBtn) {
                cancelAddBtn.addEventListener('click', () => {
                    addUserModal.classList.add('hidden');
                    if (addUserForm) {
                        addUserForm.reset();
                        this.clearAllValidationErrors();
                    }
                });
            }
        }
        
        if (editUserModal) {
            const cancelEditBtn = document.getElementById('cancel-edit-user-btn');
            if (cancelEditBtn) {
                cancelEditBtn.addEventListener('click', () => {
                    editUserModal.classList.add('hidden');
                    if (editUserForm) {
                        editUserForm.reset();
                        this.clearAllValidationErrors();
                    }
                });
            }
        }
        
        [addUserModal, editUserModal].forEach(modal => {
            if (modal) {
                modal.addEventListener('click', (e) => {
                    if (e.target === modal) {
                        modal.classList.add('hidden');
                    }
                });
            }
        });
        
        this.setupEditUserHandlers();
        this.setupFormSubmissions(addUserForm, editUserForm);
        this.setupFormValidation(addUserForm, editUserForm);
    },
    
    setupEditUserHandlers() {
        document.querySelectorAll('.edit-user-btn').forEach(btn => {
            btn.addEventListener('click', function() {
                const userEmail = this.dataset.userEmail;
                
                fetch(`/api/users/${encodeURIComponent(userEmail)}`)
                    .then(response => response.json())
                    .then(data => {
                        if (data.success) {
                            const user = data.user;
                            const originalEmailField = document.getElementById('edit-user-original-email');
                            const emailField = document.getElementById('edit-user-email');
                            const roleField = document.getElementById('edit-user-role');
                            const statusField = document.getElementById('edit-user-status');
                            
                            if (originalEmailField) originalEmailField.value = user.email;
                            if (emailField) emailField.value = user.email;
                            if (roleField) roleField.value = user.role;
                            if (statusField) statusField.value = user.is_active.toString();
                            
                            const editUserModal = document.getElementById('user-edit-modal');
                            if (editUserModal) editUserModal.classList.remove('hidden');
                        } else {
                            Utils.showError('Error loading user data: ' + data.error);
                        }
                    })
                    .catch(error => {
                        console.error('Error:', error);
                        Utils.showError('Error loading user data');
                    });
            });
        });
    },
    
    setupFormSubmissions(addUserForm, editUserForm) {
        if (addUserForm) {
            addUserForm.addEventListener('submit', this.handleAddUser.bind(this));
        }
        
        if (editUserForm) {
            editUserForm.addEventListener('submit', this.handleEditUser.bind(this));
        }
    },
    
    async handleAddUser(e) {
        e.preventDefault();
        if (!this.validateUserForm(e.target, 'add-user-email', 'userEmailError', 'add-user-form-error')) {
            return;
        }
        const formData = new FormData(e.target);
        const userData = {
            email: formData.get('email'),
            role: formData.get('role'),
            is_active: formData.get('is_active') === 'true'
        };
        
        try {
            const response = await fetch('/api/users', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(userData)
            });
            
            const data = await response.json();
            if (data.success) {
                location.reload();
            } else {
                Utils.showError('Error adding user: ' + data.error);
            }
        } catch (error) {
            console.error('Error:', error);
            Utils.showError('Error adding user');
        }
    },
    
    async handleEditUser(e) {
        e.preventDefault();
        
        if (!this.validateUserForm(e.target, 'edit-user-email', 'edit-user-email-error', 'edit-user-form-error')) {
            return;
        }
        
        const formData = new FormData(e.target);
        const userData = {
            role: formData.get('role'),
            is_active: formData.get('is_active') === 'true'
        };
        const originalEmail = formData.get('original_email');
        
        try {
            const response = await fetch(`/api/users/${encodeURIComponent(originalEmail)}`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(userData)
            });
            
            const data = await response.json();
            if (data.success) {
                location.reload();
            } else {
                Utils.showError('Error updating user: ' + data.error);
            }
        } catch (error) {
            console.error('Error:', error);
            Utils.showError('Error updating user');
        }
    },
    
    setupFormValidation(addUserForm, editUserForm) {
        if (addUserForm) {
            this.setupUserValidation(addUserForm, 'add-user-email', 'userEmailError', 'add-user-form-error');
        }
        if (editUserForm) {
            this.setupUserValidation(editUserForm, 'edit-user-email', 'edit-user-email-error', 'edit-user-form-error');
        }
    },
    
    setupUserValidation(form, emailInputId, emailErrorId, formErrorId) {
        const emailInput = form.querySelector(`#${emailInputId}`);
        const emailError = form.querySelector(`#${emailErrorId}`);
        
        if (emailInput && emailError) {
            emailInput.addEventListener('input', () => {
                this.validateUserEmail(emailInput, emailError);
                this.clearFormError(form, formErrorId);
            });
            
            emailInput.addEventListener('blur', () => {
                this.validateUserEmail(emailInput, emailError);
            });
            
            emailInput.addEventListener('focus', () => {
                this.clearValidationError(emailInput, emailError);
            });
        }
        
        form.addEventListener('submit', (e) => {
            if (!this.validateUserForm(form, emailInputId, emailErrorId, formErrorId)) {
                e.preventDefault();
            }
        });
    },
    
    validateUserEmail(input, errorElement) {
        const validation = EmailValidator.validate(input.value);
        
        if (!validation.isValid) {
            EmailValidator.applyValidationState(input, false, errorElement);
            EmailValidator.showError(errorElement, validation.message);
            return false;
        } else {
            EmailValidator.applyValidationState(input, true, errorElement);
            return true;
        }
    },
    
    validateUserForm(form, emailInputId, emailErrorId, formErrorId) {
        const emailInput = form.querySelector(`#${emailInputId}`);
        const emailError = form.querySelector(`#${emailErrorId}`);
        
        if (!emailInput || !emailError) return true;
        
        const isValid = this.validateUserEmail(emailInput, emailError);
        
        if (!isValid) {
            const formError = form.querySelector(`#${formErrorId}`);
            if (formError) {
                formError.textContent = 'Please fix the validation errors above.';
                formError.classList.remove('hidden');
            }
        }
        
        return isValid;
    },
    
    clearValidationError(input, errorElement) {
        EmailValidator.clearError(input, errorElement);
    },
    
    clearFormError(form, formErrorId) {
        const formError = form.querySelector(`#${formErrorId}`);
        if (formError) {
            formError.classList.add('hidden');
        }
    },
    
    clearAllValidationErrors() {
        const forms = [
            { form: document.getElementById('add-user-form'), errorId: 'add-user-form-error' },
            { form: document.getElementById('edit-user-form'), errorId: 'edit-user-form-error' }
        ];
        
        forms.forEach(({ form, errorId }) => {
            if (form) {
                const emailInput = form.querySelector('input[type="email"]');
                const emailError = form.querySelector('.text-red-600');
                if (emailInput && emailError) {
                    this.clearValidationError(emailInput, emailError);
                }
                this.clearFormError(form, errorId);
            }
        });
    }
};

// New Batch form: upload + preview + submission
const NewBatchForm = {
    modelInput: null,
    swatchInput: null,
    form: null,
    _pendingPayload: null,

    cleanup() {
        const dropZones = document.querySelectorAll('.drop-zone');
        dropZones.forEach(dropZone => {
            dropZone.removeEventListener('dragover', window.handleDragOver);
            dropZone.removeEventListener('dragenter', window.handleDragEnter);
            dropZone.removeEventListener('dragleave', window.handleDragLeave);
            dropZone.removeEventListener('keydown', window.handleDropZoneKeydown);
            dropZone.removeEventListener('drop', () => {});
            dropZone.removeEventListener('click', () => {});
        });

        if (this.modelInput) {
            this.modelInput.removeEventListener('change', () => {});
        }

        if (this.swatchInput) {
            this.swatchInput.removeEventListener('change', () => {});
        }
    },

    init() {
        this.form = document.getElementById('new-batch-form');
        this.modelInput = document.getElementById('model-upload');
        this.swatchInput = document.getElementById('swatch-upload');
        this.cadInput = document.getElementById('cad-upload');

        // Clean up any existing event listeners
        this.cleanup();

        // Set up file input change handlers
        if (this.modelInput) {
            this.modelInput.addEventListener('change', () => this.handleFileChange(this.modelInput));
        }

        if (this.swatchInput) {
            this.swatchInput.addEventListener('change', () => this.handleFileChange(this.swatchInput));
        }

        // Add click event listeners to drop zones to trigger file input
        const modelDropZone = document.getElementById('model-drop-zone');
        const swatchDropZone = document.getElementById('swatch-drop-zone');
        const cadDropZone = document.getElementById('cad-drop-zone');

        if (modelDropZone) {
            modelDropZone.addEventListener('click', () => this.modelInput.click());
        }

        if (swatchDropZone) {
            swatchDropZone.addEventListener('click', () => this.swatchInput.click());
        }

        if (cadDropZone) {
            cadDropZone.addEventListener('click', () => this.cadInput.click());
        }

        // Set up CAD file input change handler
        if (this.cadInput) {
            this.cadInput.addEventListener('change', () => this.handleFileChange(this.cadInput));
        }

        // Set up drag and drop event listeners
        this.setupDragAndDrop();

        // Load image usage information
        this.loadImageUsage();

        // Add refresh button event listener
        const refreshButton = document.getElementById('refresh-usage');
        if (refreshButton) {
            refreshButton.addEventListener('click', () => this.loadImageUsage());
        }

        if (this.form) {
            this.form.addEventListener('submit', async (e) => {
                e.preventDefault();
                const formError = document.getElementById('form-error');
                if (formError) {
                    formError.classList.add('hidden');
                    formError.textContent = '';
                }

                // Client validation
                if (!NewBatchValidator.validateForm()) {
                    return;
                }

                // Ensure files are uploaded to server and we have returned filenames
                const modelFilename = this.modelInput?.dataset.serverFilename;
                const swatchFilename = this.swatchInput?.dataset.serverFilename;
                if (!modelFilename || !swatchFilename) {
                    if (formError) {
                        formError.classList.remove('hidden');
                    }
                    return;
                }

                try {
                    const cadInput = document.getElementById('cad-upload');
                    const cadFilename = cadInput?.dataset.serverFilename;

                    const payload = {
                        batch_name: document.getElementById('batchName')?.value?.trim() || '',
                        model_image: modelFilename,
                        swatch_image: swatchFilename,
                        cad_design: cadFilename || null,
                        instructions: document.getElementById('garmentInstructions')?.value?.trim() || '',
                        initial_attempts: parseInt(document.getElementById('initialAttempts')?.value || '1', 10)
                    };

                    await this._submitBatchPayload(payload, formError);
                } catch (err) {
                    console.error('Create batch error:', err);
                    if (formError) {
                        formError.textContent = `Error: ${err.message || 'Unable to create batch'}`;
                        formError.classList.remove('hidden');
                    }
                }
            });
        }

        // Wire up limit-warning modal buttons
        const limitModal = document.getElementById('limit-warning-modal');
        if (limitModal) {
            document.getElementById('limit-modal-close')?.addEventListener('click', () => limitModal.classList.remove('show'));
            document.getElementById('limit-modal-cancel')?.addEventListener('click', () => limitModal.classList.remove('show'));
            document.getElementById('limit-modal-confirm')?.addEventListener('click', async () => {
                limitModal.classList.remove('show');
                if (this._pendingPayload) {
                    const formError = document.getElementById('form-error');
                    if (formError) { formError.classList.add('hidden'); formError.textContent = ''; }
                    try {
                        await this._submitBatchPayload({ ...this._pendingPayload, force_override: true }, formError);
                    } catch (err) {
                        console.error('Force-override batch error:', err);
                        if (formError) {
                            formError.textContent = `Error: ${err.message || 'Unable to create batch'}`;
                            formError.classList.remove('hidden');
                        }
                    }
                }
            });
        }
    },

    async _submitBatchPayload(payload, formError) {
        const res = await fetch('/api/create-batch', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const data = await res.json();

        if (!res.ok && data.limit_exceeded) {
            this._pendingPayload = payload;
            const limitType = data.limit_type === 'daily' ? 'daily' : 'monthly';
            const msgEl = document.getElementById('limit-warning-message');
            if (msgEl) msgEl.textContent = data.error || `Your ${limitType} image limit has been reached.`;
            document.getElementById('limit-warning-modal')?.classList.add('show');
            return;
        }

        if (!res.ok || !data.success) {
            throw new Error(data.error || 'Failed to create batch');
        }

        this._pendingPayload = null;
        if (data.queue_position) {
            alert(`Batch created successfully! Your job is queued at position ${data.queue_position}.`);
        } else {
            alert('Batch created successfully! Processing has started.');
        }
        window.location.href = '/dashboard';
    },

    resetFileUploadUI(inputEl, fileType) {
        const previewContainer = document.getElementById(`${fileType}-preview`);
        const previewImg = previewContainer?.querySelector('img');
        const errorEl = document.getElementById(`${fileType}UploadError`);
        const dropZone = DropZoneHelpers.getDropZone(inputEl.id);

        // Reset UI elements
        errorEl?.classList.add('hidden');
        DropZoneHelpers.updateDropZoneText(inputEl.id, null);
        if (previewContainer) previewContainer.classList.add('hidden');
        if (previewImg) previewImg.src = '';
        inputEl.dataset.serverFilename = '';
        
        return { previewContainer, previewImg, errorEl, dropZone };
    },

    validateAndUpdateUI(inputEl, file, fileType) {
        const { previewContainer, previewImg, errorEl } = this.resetFileUploadUI(inputEl, fileType);
        
        // Validate file
        const validation = DropZoneHelpers.validateFileType(file);
        if (!validation.isValid) {
            const message = UploadError.getMessage(validation.error, validation.details);
            if (errorEl) {
                errorEl.textContent = message;
                errorEl.classList.remove('hidden');
            }
            DropZoneHelpers.updateAccessibilityStatus(message);
            return false;
        }

        // Update UI with valid file
        DropZoneHelpers.updateDropZoneText(inputEl.id, file.name);
        if (previewImg && previewContainer) {
            previewImg.src = URL.createObjectURL(file);
            previewContainer.classList.remove('hidden');
        }
        return true;
    },

    async uploadFileToServer(inputEl, file) {
        const dropZone = DropZoneHelpers.getDropZone(inputEl.id);
        const errorEl = document.getElementById(`${inputEl.id.split('-')[0]}UploadError`);

        try {
            DropZoneHelpers.setLoadingState(dropZone, true);
            
            const formData = new FormData();
            formData.append('file', file);
            const res = await fetch('/api/upload', { method: 'POST', body: formData });
            const data = await res.json();
            
            if (!res.ok || !data.success) {
                throw new Error(data.error || 'Upload failed');
            }
            
            inputEl.dataset.serverFilename = data.filename;
            DropZoneHelpers.setLoadingState(dropZone, false, file.name);
            DropZoneHelpers.updateAccessibilityStatus('File uploaded successfully');
        } catch (err) {
            console.error('Upload error:', err);
            const message = UploadError.getMessage(UploadError.UPLOAD_FAILED, { message: err.message });
            if (errorEl) {
                errorEl.textContent = message;
                errorEl.classList.remove('hidden');
            }
            DropZoneHelpers.updateAccessibilityStatus(message);
            // Keep the "Uploading..." text in case of error
            dropZone.classList.remove('uploading');
        }
    },

    async handleFileChange(inputEl) {
        const id = inputEl.id;
        const fileType = id.split('-')[0]; // 'model' or 'swatch'
        const isModel = fileType === 'model';
        
        const file = inputEl.files && inputEl.files[0];
        if (!file) return;

        if (this.validateAndUpdateUI(inputEl, file, fileType)) {
            await this.uploadFileToServer(inputEl, file);
        }

        // Validate via existing validator
        const validator = isModel ? NewBatchValidator.validators.modelUpload : NewBatchValidator.validators.swatchUpload;
        const validation = validator.validate(inputEl);
        const errorEl = document.getElementById(isModel ? 'modelUploadError' : 'swatchUploadError');
        NewBatchValidator.applyValidationState(inputEl, validation.isValid, errorEl);
        if (!validation.isValid) {
            NewBatchValidator.showError(errorEl, validation.message);
            return;
        }

        // Upload to server
        try {
            const formData = new FormData();
            formData.append('file', file);
            const res = await fetch('/api/upload', { method: 'POST', body: formData });
            const data = await res.json();
            if (!res.ok || !data.success) {
                throw new Error(data.error || 'Upload failed');
            }
            // Save server filename for batch creation
            inputEl.dataset.serverFilename = data.filename;
        } catch (err) {
            console.error('Upload error:', err);
            if (errorEl) {
                errorEl.textContent = `Upload error: ${err.message || 'Unknown error'}`;
                errorEl.classList.remove('hidden');
            }
        }
    },

    setupDragAndDrop() {
        const dropZones = document.querySelectorAll('.drop-zone');
        const supportLevel = DragDropSupport.getSupportLevel();
        
        dropZones.forEach(dropZone => {
            const inputId = dropZone.getAttribute('data-input-id');
            if (!inputId) return;

            // Always add keyboard navigation
            dropZone.addEventListener('keydown', (event) => window.handleDropZoneKeydown(event, inputId));
            
            // Add drag and drop events only if supported
            if (supportLevel === 'full') {
                dropZone.addEventListener('dragover', window.handleDragOver);
                dropZone.addEventListener('dragenter', window.handleDragEnter);
                dropZone.addEventListener('dragleave', window.handleDragLeave);
                dropZone.addEventListener('drop', (event) => window.handleFileDrop(event, inputId));
                
                // Add visual indicator that drag and drop is supported
                dropZone.setAttribute('aria-label', dropZone.getAttribute('aria-label') + ' Drag and drop is supported.');
            } else if (supportLevel === 'partial') {
                // Add basic drag events but with fallback messaging
                dropZone.addEventListener('dragover', (e) => {
                    e.preventDefault();
                    alert('Drag and drop is partially supported in your browser. Please use the click to browse option for best results.');
                });
            } else {
                // No drag and drop support - update aria-label
                const currentLabel = dropZone.getAttribute('aria-label');
                dropZone.setAttribute('aria-label', currentLabel.replace('Click to browse or drag and drop', 'Click to browse'));
            }
        });
        
        // Log support level for debugging
        console.log(`Drag and drop support level: ${supportLevel}`);
    },

    async loadImageUsage() {
        try {
            const response = await fetch('/api/user/image-usage');
            if (response.ok) {
                const data = await response.json();
                
                // Update the display elements
                const imagesToday = document.getElementById('images-today');
                const imagesTotal = document.getElementById('images-total');
                const dailyLimit = document.getElementById('daily-limit');
                const totalLimit = document.getElementById('total-limit');
                const remainingToday = document.getElementById('remaining-today');
                const remainingTotal = document.getElementById('remaining-total');
                
                if (imagesToday) imagesToday.textContent = data.images_today;
                if (imagesTotal) imagesTotal.textContent = data.images_this_month;
                if (dailyLimit) dailyLimit.textContent = `Limit: ${data.daily_limit}`;
                if (totalLimit) totalLimit.textContent = `Limit: ${data.monthly_limit}`;

                const fmtRemaining = (n) => n < 0 ? `${Math.abs(n)} over limit` : `${n} remaining`;
                if (remainingToday) remainingToday.textContent = fmtRemaining(data.remaining_today);
                if (remainingTotal) remainingTotal.textContent = fmtRemaining(data.remaining_this_month);

                const criticalThreshold = 5;

                if (data.remaining_today <= criticalThreshold) {
                    if (remainingToday) remainingToday.classList.add('text-red-600', 'font-semibold');
                } else {
                    if (remainingToday) remainingToday.classList.remove('text-red-600', 'font-semibold');
                }

                if (data.remaining_this_month <= criticalThreshold) {
                    if (remainingTotal) remainingTotal.classList.add('text-red-600', 'font-semibold');
                } else {
                    if (remainingTotal) remainingTotal.classList.remove('text-red-600', 'font-semibold');
                }
                
                // Show warnings for approaching limits
                this.updateUsageWarnings(data);
                
            } else {
                console.error('Failed to fetch image usage:', response.status);
            }
        } catch (error) {
            console.error('Error loading image usage:', error);
        }
    },

    updateUsageWarnings(data) {
        const warningsContainer = document.getElementById('usage-warnings');
        const dailyWarning = document.getElementById('daily-warning');
        const totalWarning = document.getElementById('total-warning');
        const dailyWarningText = document.getElementById('daily-warning-text');
        const totalWarningText = document.getElementById('total-warning-text');
        
        // Check if elements exist before using them
        if (!dailyWarning || !totalWarning || !dailyWarningText || !totalWarningText) {
            console.warn('Usage warning elements not found in DOM');
            return;
        }
        
        let showWarnings = false;
        
        const warningThreshold = 10;

        if (data.remaining_today <= warningThreshold && data.remaining_today > 0) {
            dailyWarning.classList.remove('hidden');
            dailyWarningText.textContent = `You have ${data.remaining_today} images remaining today.`;
            showWarnings = true;
        } else if (data.remaining_today <= 0) {
            dailyWarning.classList.remove('hidden');
            dailyWarningText.textContent = 'Daily limit reached. You cannot generate more images today.';
            showWarnings = true;
        } else {
            dailyWarning.classList.add('hidden');
        }

        if (data.remaining_this_month <= warningThreshold && data.remaining_this_month > 0) {
            totalWarning.classList.remove('hidden');
            totalWarningText.textContent = `You have ${data.remaining_this_month} images remaining this month.`;
            showWarnings = true;
        } else if (data.remaining_this_month <= 0) {
            totalWarning.classList.remove('hidden');
            totalWarningText.textContent = 'Monthly limit reached. You cannot generate more images this month.';
            showWarnings = true;
        } else {
            totalWarning.classList.add('hidden');
        }
        
        // Show/hide warnings container
        if (warningsContainer) {
            warningsContainer.classList.toggle('hidden', !showWarnings);
        }
    }
};

// Image Dimension Warning Utility
const ImageDimensionWarning = {
    MIN_WIDTH: 500,
    MIN_HEIGHT: 500,
    
    /**
     * Check if image dimensions are below minimum and add warning indicator
     * @param {HTMLElement} imgElement - The img element to check
     * @param {number} width - Image width in pixels
     * @param {number} height - Image height in pixels
     * @param {string} imageType - Type of image: 'model', 'swatch', or 'cad'
     */
    addWarningIfNeeded(imgElement, width, height, imageType = 'image') {
        if (!imgElement || !width || !height) return;
        
        // Check if dimensions are below minimum
        if (width < this.MIN_WIDTH || height < this.MIN_HEIGHT) {
            // Check if warning already exists
            if (imgElement.parentElement && imgElement.parentElement.classList.contains('image-wrapper')) {
                return; // Warning already added
            }
            
            // Wrap the image in a container
            const wrapper = document.createElement('div');
            wrapper.className = 'image-wrapper';
            imgElement.parentNode.insertBefore(wrapper, imgElement);
            wrapper.appendChild(imgElement);
            
            // Create warning indicator
            const warning = document.createElement('div');
            warning.className = 'dimension-warning';
            warning.innerHTML = '!';
            
            // Create tooltip
            const tooltip = document.createElement('div');
            tooltip.className = 'dimension-warning-tooltip';
            const reason = this.getWarningReason(width, height, imageType);
            tooltip.textContent = reason;
            warning.appendChild(tooltip);
            
            wrapper.appendChild(warning);
        }
    },
    
    /**
     * Get warning reason message
     */
    getWarningReason(width, height, imageType) {
        const typeName = imageType === 'model' ? 'Model' : imageType === 'swatch' ? 'Swatch' : imageType === 'cad' ? 'CAD' : 'Image';
        return `${typeName} image dimensions (${width}x${height}px) are below the minimum required size of ${this.MIN_WIDTH}x${this.MIN_HEIGHT}px. This may result in poor quality output.`;
    },
    
    /**
     * Process all images in a container and add warnings
     * @param {HTMLElement|string} container - Container element or selector
     * @param {Object} imageData - Object mapping image URLs to dimension data
     */
    processImages(container, imageData) {
        const containerEl = typeof container === 'string' ? document.querySelector(container) : container;
        if (!containerEl) return;
        
        const images = containerEl.querySelectorAll('img');
        images.forEach(img => {
            const url = img.src || img.getAttribute('src');
            if (!url) return;
            
            // Find matching image data
            let dimensions = null;
            let imageType = 'image';
            
            // Check if this is a model image
            if (imageData.models) {
                const model = imageData.models.find(m => m.file_url === url || m.url === url);
                if (model && model.width && model.height) {
                    dimensions = { width: model.width, height: model.height };
                    imageType = 'model';
                }
            }
            
            // Check if this is a swatch image
            if (!dimensions && imageData.swatches) {
                const swatch = imageData.swatches.find(s => 
                    s.swatch_image_url === url || s.swUrl === url || s.swatchUrl === url
                );
                if (swatch && swatch.swatch_width && swatch.swatch_height) {
                    dimensions = { width: swatch.swatch_width, height: swatch.swatch_height };
                    imageType = 'swatch';
                }
            }
            
            // Check if this is a CAD image
            if (!dimensions && imageData.swatches) {
                const cad = imageData.swatches.find(s => 
                    s.cad_image_url === url || s.cadUrl === url || s.cadUrl === url
                );
                if (cad && cad.cad_width && cad.cad_height) {
                    dimensions = { width: cad.cad_width, height: cad.cad_height };
                    imageType = 'cad';
                }
            }
            
            if (dimensions) {
                this.addWarningIfNeeded(img, dimensions.width, dimensions.height, imageType);
            }
        });
    }
};

// Main initialization
document.addEventListener('DOMContentLoaded', () => {
    // Initialize all modules
    NewBatchValidator.setupValidation();
    NewBatchForm.init();
    Lightbox.init();
    Dropdown.init();
    CSVDownload.init();
    JobStatusManager.init();
    UserManager.init();
    
    // Check if we're on the history page and should auto-refresh
    if (window.location.pathname === '/history') {
        // Check if we came from a review page (indicated by a URL parameter)
        const urlParams = new URLSearchParams(window.location.search);
        if (urlParams.get('refresh') === 'true') {
            // Auto-refresh the page to get updated data
            setTimeout(() => {
                window.location.reload();
            }, 1000);
        }
    }
    
    // Setup login form validation if on login page
    const loginForm = document.getElementById('loginForm');
    if (loginForm) {
        const emailInput = loginForm.querySelector('#email');
        const emailError = loginForm.querySelector('#emailError');
        
        if (emailInput && emailError) {
            // Add blur validation
            emailInput.addEventListener('blur', () => {
                window.validateEmail(emailInput);
            });
            
            // Add focus event to clear errors
            emailInput.addEventListener('focus', () => {
                EmailValidator.clearError(emailInput, emailError);
            });
            
                            // Add form submission validation
                loginForm.addEventListener('submit', (e) => {
                    const validation = EmailValidator.validate(emailInput.value);
                    if (!validation.isValid) {
                        e.preventDefault();
                        EmailValidator.applyValidationState(emailInput, false, emailError);
                        EmailValidator.showError(emailError, validation.message);
                        emailInput.focus();
                    }
                });
        }
    }
    
    // Initialize batch manager if on batch page
    const batchIdElement = document.querySelector('[data-batch-id]');
    if (batchIdElement) {
        const batchId = batchIdElement.getAttribute('data-batch-id');
        const currentStatus = batchIdElement.getAttribute('data-status');
        BatchManager.currentStatus = currentStatus;
        BatchManager.init(batchId);
    }
    
    // Initialize batch manager if on review results page (using job-id)
    const jobIdElement = document.querySelector('[data-job-id]');
    if (jobIdElement) {
        const jobId = jobIdElement.getAttribute('data-job-id');
        const statusBadge = document.getElementById('status-badge');
        let currentStatus = 'unknown';
        if (statusBadge) {
            if (statusBadge.textContent.includes('Pending')) currentStatus = 'pending';
            else if (statusBadge.textContent.includes('Running')) currentStatus = 'running';
            else if (statusBadge.textContent.includes('Completed')) currentStatus = 'completed';
            else if (statusBadge.textContent.includes('Failed')) currentStatus = 'failed';
        }
        BatchManager.currentStatus = currentStatus;
        BatchManager.init(jobId);
    }
});

// Export utility functions for global use
window.StatusBadge = StatusBadge;
window.Utils = Utils;

// Global validation functions for HTML oninput attributes
window.validateUserEmail = function(input) {
    const errorElement = input.parentElement.querySelector('#userEmailError');
    if (errorElement) {
        UserManager.validateUserEmail(input, errorElement);
    }
};

window.validateEmail = function(input) {
    const errorElement = input.parentElement.querySelector('#emailError');
    if (errorElement) {
        const validation = EmailValidator.validate(input.value);
        EmailValidator.applyValidationState(input, validation.isValid, errorElement);
        if (!validation.isValid) {
            EmailValidator.showError(errorElement, validation.message);
        } else {
            errorElement.classList.add('hidden');
        }
    }
};

// Global validation helpers referenced by HTML attributes on new batch page
window.validateBatchName = function(input) {
    const errorElement = document.getElementById('batchNameError');
    const v = NewBatchValidator.validators.batchName.validate(input);
    NewBatchValidator.applyValidationState(input, v.isValid, errorElement);
    if (!v.isValid) NewBatchValidator.showError(errorElement, v.message);
};

window.validateGarmentInstructions = function(input) {
    const errorElement = document.getElementById('garmentInstructionsError');
    const v = NewBatchValidator.validators.garmentInstructions.validate(input);
    NewBatchValidator.applyValidationState(input, v.isValid, errorElement);
    if (!v.isValid) NewBatchValidator.showError(errorElement, v.message);
};

window.validateInitialAttempts = function(input) {
    const errorElement = document.getElementById('initialAttemptsError');
    const v = NewBatchValidator.validators.initialAttempts.validate(input);
    NewBatchValidator.applyValidationState(input, v.isValid, errorElement);
    if (!v.isValid) NewBatchValidator.showError(errorElement, v.message);
};

// Error handling constants
const UploadError = {
    UNSUPPORTED_BROWSER: 'UNSUPPORTED_BROWSER',
    INVALID_FILE_TYPE: 'INVALID_FILE_TYPE',
    UPLOAD_FAILED: 'UPLOAD_FAILED',
    FILE_TOO_LARGE: 'FILE_TOO_LARGE',
    
    getMessage(code, details = {}) {
        const messages = {
            [this.UNSUPPORTED_BROWSER]: 'Your browser does not support this feature. Please use the browse button instead.',
            [this.INVALID_FILE_TYPE]: `Please select a valid image file. Supported formats: ${details.formats || 'JPG, PNG, GIF, WEBP'}.`,
            [this.UPLOAD_FAILED]: `Upload failed: ${details.message || 'Unknown error'}`,
            [this.FILE_TOO_LARGE]: `File size must be less than ${details.maxSize || '10MB'}`
        };
        return messages[code] || 'An unknown error occurred';
    }
};

// Feature detection for drag and drop support
const DragDropSupport = {
    // Static method to check basic drag and drop support
    checkBasicSupport() {
        return 'draggable' in document.createElement('div') &&
               'ondrop' in document.createElement('div');
    },

    // Static method to check DataTransfer API support
    checkDataTransferSupport() {
        try {
            return typeof DataTransfer !== 'undefined' &&
                   DataTransfer.prototype.items &&
                   typeof DataTransfer.prototype.items.add === 'function';
        } catch (e) {
            return false;
        }
    },

    // Static method to check full support
    isSupported() {
        return this.checkBasicSupport() && this.checkDataTransferSupport();
    },

    // Static method to get support level
    getSupportLevel() {
        if (this.isSupported()) {
            return 'full';
        } else if (this.checkBasicSupport()) {
            return 'partial';
        } else {
            return 'none';
        }
    }
};

// Shared helper functions to eliminate code duplication
const DropZoneHelpers = {
    // Constants
    MAX_FILE_SIZE: 10 * 1024 * 1024, // 10MB
    ALLOWED_TYPES: ['image/jpeg', 'image/png', 'image/webp', 'image/gif'],
    
    // Update accessibility status
    updateAccessibilityStatus(message) {
        const status = document.getElementById('upload-status');
        if (status) {
            status.textContent = message;
        }
    },
    
    // Set loading state
    setLoadingState(dropZone, isLoading, filename = null) {
        if (!dropZone) return;
        
        if (isLoading) {
            dropZone.classList.add('uploading');
            const span = dropZone.querySelector('span');
            if (span) {
                span.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Uploading...';
            }
            this.updateAccessibilityStatus('File upload in progress');
        } else if (filename) {
            dropZone.classList.remove('uploading');
            const span = dropZone.querySelector('span');
            if (span) {
                span.innerHTML = `<i class="fa-solid fa-check"></i> ${escapeHtml(filename)}`;
            }
            this.updateAccessibilityStatus('File upload complete');
        }
    },
    // Update drop zone text with filename
    updateDropZoneText(inputId, filename) {
        const dropZoneId = inputId.replace('-upload', '-drop-zone');
        const dropZone = document.getElementById(dropZoneId);
        const span = dropZone?.querySelector('span');
        if (span) {
            span.textContent = filename || `Upload/Drop ${inputId.includes('model') ? 'Model' : 'Swatch'} Here`;
        }
    },

    // Get drop zone by input ID
    getDropZone(inputId) {
        const dropZoneId = inputId.replace('-upload', '-drop-zone');
        return document.getElementById(dropZoneId);
    },

    // Validate file type
    validateFileType(file) {
        if (!this.ALLOWED_TYPES.includes(file.type)) {
            return { 
                isValid: false, 
                error: UploadError.INVALID_FILE_TYPE,
                details: { formats: this.ALLOWED_TYPES.map(t => t.split('/')[1].toUpperCase()).join(', ') }
            };
        }
        
        if (file.size > this.MAX_FILE_SIZE) {
            return {
                isValid: false,
                error: UploadError.FILE_TOO_LARGE,
                details: { maxSize: '10MB' }
            };
        }
        
        return { isValid: true };
    },

    // Safely assign file to input with error handling
    assignFileToInput(input, file) {
        try {
            // Use feature detection first
            const supportLevel = DragDropSupport.getSupportLevel();
            if (supportLevel !== 'full') {
                throw new Error('Browser does not fully support drag and drop');
            }

            // Create DataTransfer instance safely
            let dataTransfer;
            try {
                dataTransfer = new DataTransfer();
            } catch (e) {
                throw new Error('Failed to create DataTransfer instance');
            }

            // Add file safely
            try {
                dataTransfer.items.add(file);
            } catch (e) {
                throw new Error('Failed to add file to DataTransfer');
            }

            // Assign files safely
            try {
                input.files = dataTransfer.files;
            } catch (e) {
                throw new Error('Failed to assign files to input');
            }

            return { success: true };
        } catch (error) {
            console.error('Failed to assign file to input:', error);
            
            // Map errors to user-friendly messages
            const errorMessages = {
                'Browser does not fully support drag and drop': 
                    'Your browser does not fully support drag and drop. Please use the browse button instead.',
                'Failed to create DataTransfer instance': 
                    'Your browser does not support modern file handling. Please use the browse button.',
                'Failed to add file to DataTransfer': 
                    'Unable to process the dropped file. Please try using the browse button.',
                'Failed to assign files to input': 
                    'Unable to handle the dropped file. Please use the browse button instead.'
            };
            
            const userMessage = errorMessages[error.message] || 
                              'Unable to process the dropped file. Please use the browse button instead.';
            
            return { 
                success: false, 
                error: userMessage 
            };
        }
    }
};

// Unified file upload validation function to eliminate code duplication
window.validateFileUpload = function(input, fileType) {
    const errorElement = document.getElementById(fileType === 'model' ? 'modelUploadError' : 'swatchUploadError');
    const v = NewBatchValidator.validators[fileType === 'model' ? 'modelUpload' : 'swatchUpload'].validate(input);
    
    // Update the span text in the drop zone using shared helper
    if (input.files[0]) {
        DropZoneHelpers.updateDropZoneText(input.id, input.files[0].name);
    }
    
    NewBatchValidator.applyValidationState(input, v.isValid, errorElement);
    if (!v.isValid) NewBatchValidator.showError(errorElement, v.message);
    NewBatchForm.handleFileChange(input);
};

// Unified file upload validation function to eliminate code duplication
const validateFileUpload = function(input, fileType) {
    const errorElement = document.getElementById(fileType === 'model' ? 'modelUploadError' : 
                                              fileType === 'swatch' ? 'swatchUploadError' :
                                              'cadUploadError');
    const v = NewBatchValidator.validators[fileType + 'Upload'].validate(input);
    
    // Update the span text in the drop zone using shared helper
    if (input.files[0]) {
        DropZoneHelpers.updateDropZoneText(input.id, input.files[0].name);
    }
    
    NewBatchValidator.applyValidationState(input, v.isValid, errorElement);
    if (!v.isValid) NewBatchValidator.showError(errorElement, v.message);
    NewBatchForm.handleFileChange(input);
};

// Wrapper functions for backward compatibility
window.validateModelUpload = function(input) {
    validateFileUpload(input, 'model');
};

window.validateSwatchUpload = function(input) {
    validateFileUpload(input, 'swatch');
};

window.validateCadUpload = function(input) {
    validateFileUpload(input, 'cad');
};

// Drag and Drop functionality for file uploads
window.handleDragOver = function(event) {
    event.preventDefault();
    event.stopPropagation();
    event.currentTarget.classList.add('dragover');
};

window.handleDragEnter = function(event) {
    event.preventDefault();
    event.stopPropagation();
    event.currentTarget.classList.add('dragover');
};

window.handleDragLeave = function(event) {
    event.preventDefault();
    event.stopPropagation();
    // Only remove styling if we're leaving the drop zone entirely
    if (!event.currentTarget.contains(event.relatedTarget)) {
        event.currentTarget.classList.remove('dragover');
    }
};

window.handleFileDrop = function(event, inputId) {
    event.preventDefault();
    event.stopPropagation();
    
    // Reset styling
    event.currentTarget.classList.remove('dragover');
    
    const input = document.getElementById(inputId);
    if (!input) {
        console.error('File input not found:', inputId);
        DropZoneHelpers.updateAccessibilityStatus('Error: File input not found');
        return;
    }
    
    const files = event.dataTransfer.files;
    if (files.length === 0) {
        DropZoneHelpers.updateAccessibilityStatus('No file was dropped');
        return;
    }
    
    // Only accept the first file
    const file = files[0];
    
    // Validate file type using shared helper
    const fileValidation = DropZoneHelpers.validateFileType(file);
    if (!fileValidation.isValid) {
        const message = UploadError.getMessage(fileValidation.error, fileValidation.details);
        DropZoneHelpers.updateAccessibilityStatus(message);
        alert(message);
        return;
    }
    
    // Safely assign file to input with error handling
    const assignmentResult = DropZoneHelpers.assignFileToInput(input, file);
    if (!assignmentResult.success) {
        const message = UploadError.getMessage(UploadError.UNSUPPORTED_BROWSER);
        DropZoneHelpers.updateAccessibilityStatus(message);
        alert(message);
        return;
    }
    
    // Trigger the change event to process the file
    const changeEvent = new Event('change', { bubbles: true });
    input.dispatchEvent(changeEvent);
    
    // Update accessibility status
    DropZoneHelpers.updateAccessibilityStatus(`File ${file.name} selected successfully`);
};

// Keyboard navigation handler for drop zones
window.handleDropZoneKeydown = function(event, inputId) {
    if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        const input = document.getElementById(inputId);
        if (input) {
            input.click();
        }
    }
};
