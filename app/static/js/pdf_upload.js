const MAX_PDF_BYTES = 10 * 1024 * 1024; // 10 MB (matches backend MAX_PDF_SIZE)
const LARGE_FILE_HINT_BYTES = 1 * 1024 * 1024; // 1 MB

function formatFileSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const PPTX_MIME = 'application/vnd.openxmlformats-officedocument.presentationml.presentation';

function validatePdfFile(file) {
  if (!file) {
    return { valid: false, message: 'No file selected.' };
  }

  const name = file.name.toLowerCase();
  const isPdf = file.type === 'application/pdf' || name.endsWith('.pdf');
  const isPptx = file.type === PPTX_MIME || name.endsWith('.pptx');

  if (name.endsWith('.ppt')) {
    return {
      valid: false,
      message:
        'Old PowerPoint files (.ppt) are not supported. Save the file as .pptx and try again.',
    };
  }

  if (!isPdf && !isPptx) {
    return { valid: false, message: 'Please select a PDF (.pdf) or PowerPoint (.pptx) file.' };
  }

  if (file.size === 0) {
    return { valid: false, message: 'The selected file is empty.' };
  }

  if (file.size > MAX_PDF_BYTES) {
    return { valid: false, message: 'File must be 10 MB or smaller.' };
  }

  return { valid: true, message: '' };
}

function renderSelectedState(elements, file) {
  const { dropzone, emptyView, selectedView, filenameEl, filesizeEl, errorEl, hintEl } = elements;

  filenameEl.textContent = file.name;
  filesizeEl.textContent = formatFileSize(file.size);

  emptyView.classList.add('hidden');
  selectedView.classList.remove('hidden');
  selectedView.classList.add('flex');

  dropzone.classList.remove('border-dashed', 'border-gray-300', 'border-red-400', 'bg-gray-50');
  dropzone.classList.add('border-solid', 'border-gray-900', 'bg-white');

  errorEl.textContent = '';
  errorEl.classList.add('hidden');

  if (hintEl) {
    if (file.size >= LARGE_FILE_HINT_BYTES) {
      hintEl.textContent = 'Large file detected — it will be cleaned and processed in sections.';
      hintEl.classList.remove('hidden');
    } else {
      hintEl.textContent = '';
      hintEl.classList.add('hidden');
    }
  }
}

function resetDropzone(elements, errorMessage = '') {
  const { dropzone, input, emptyView, selectedView, filenameEl, filesizeEl, errorEl, hintEl } =
    elements;

  input.value = '';
  filenameEl.textContent = '';
  filesizeEl.textContent = '';

  selectedView.classList.add('hidden');
  selectedView.classList.remove('flex');
  emptyView.classList.remove('hidden');

  dropzone.classList.remove('border-solid', 'border-gray-900', 'bg-white', 'bg-gray-100');
  dropzone.classList.add('border-dashed', 'bg-gray-50');

  if (hintEl) {
    hintEl.textContent = '';
    hintEl.classList.add('hidden');
  }

  if (errorMessage) {
    dropzone.classList.remove('border-gray-300');
    dropzone.classList.add('border-red-400');
    errorEl.textContent = errorMessage;
    errorEl.classList.remove('hidden');
  } else {
    dropzone.classList.remove('border-red-400');
    dropzone.classList.add('border-gray-300');
    errorEl.textContent = '';
    errorEl.classList.add('hidden');
  }
}

function initPdfDropzone(dropzone) {
  if (dropzone.dataset.initialized === 'true') return;
  dropzone.dataset.initialized = 'true';

  const elements = {
    dropzone,
    input: dropzone.querySelector('[data-pdf-input]'),
    emptyView: dropzone.querySelector('[data-pdf-empty]'),
    selectedView: dropzone.querySelector('[data-pdf-selected]'),
    filenameEl: dropzone.querySelector('[data-pdf-filename]'),
    filesizeEl: dropzone.querySelector('[data-pdf-filesize]'),
    changeBtn: dropzone.querySelector('[data-pdf-change]'),
    removeBtn: dropzone.querySelector('[data-pdf-remove]'),
    errorEl: dropzone.parentElement.querySelector('[data-pdf-error]'),
    hintEl: dropzone.parentElement.querySelector('[data-pdf-hint]'),
  };

  elements.input.addEventListener('change', () => {
    const file = elements.input.files?.[0];
    if (!file) {
      resetDropzone(elements);
      return;
    }

    const { valid, message } = validatePdfFile(file);
    if (!valid) {
      resetDropzone(elements, message);
      return;
    }

    renderSelectedState(elements, file);
  });

  elements.input.addEventListener('dragenter', () => {
    dropzone.classList.add('border-gray-900', 'bg-gray-100');
  });

  elements.input.addEventListener('dragleave', () => {
    dropzone.classList.remove('bg-gray-100');
    if (!elements.input.files?.length) {
      dropzone.classList.remove('border-gray-900');
    }
  });

  elements.input.addEventListener('drop', () => {
    dropzone.classList.remove('bg-gray-100');
  });

  elements.changeBtn.addEventListener('click', () => {
    elements.input.click();
  });

  elements.removeBtn.addEventListener('click', () => {
    resetDropzone(elements);
  });
}

function bindAllPdfDropzones(root = document) {
  root.querySelectorAll('[data-pdf-dropzone]').forEach(initPdfDropzone);
}

if (window.htmx) {
  htmx.onLoad(bindAllPdfDropzones);
} else {
  document.addEventListener('DOMContentLoaded', () => bindAllPdfDropzones());
}
