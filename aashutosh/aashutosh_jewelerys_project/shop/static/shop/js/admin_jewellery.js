// admin_jewellery.js
(function () {
  const MAX_IMAGE_BYTES = 15 * 1024 * 1024; // 15 MB per file
  const MAX_AGGREGATE_BYTES = 45 * 1024 * 1024; // 45 MB combined per request
  const ALLOWED_IMAGE_EXTS = ['.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp'];

  function parseVal(id) {
    const el = document.getElementById(id);
    if (!el) return 0;
    const v = el.value ? el.value.replace(/,/g, '') : '';
    const num = parseFloat(v);
    return isNaN(num) ? 0 : num;
  }

  function formatNum(n) {
    return (Math.round((n + Number.EPSILON) * 100) / 100).toFixed(2);
  }

  function getActiveMetalValue() {
    const metalTypeEl = document.getElementById('id_metal_type');
    const metalType = metalTypeEl ? metalTypeEl.value : 'GOLD';
    if (metalType === 'SILVER') {
      return parseVal('id_silver_value') || parseVal('id_gold_value');
    }
    if (metalType === 'PLATINUM') {
      return parseVal('id_platinum_value') || parseVal('id_gold_value');
    }
    return parseVal('id_gold_value');
  }

  function updateTotal(syncPriceInput) {
    const metal = getActiveMetalValue();
    const stone = parseVal('id_stone_value');
    const making = parseVal('id_making_charges');
    const gst = parseVal('id_gst');
    const total = metal + stone + making + gst;

    const isManualEl = document.getElementById('id_is_manual_price');
    const isManual = Boolean(isManualEl && isManualEl.checked);
    const priceInput = document.getElementById('id_price');
    if (priceInput && syncPriceInput && (isManual || total > 0)) {
      priceInput.value = formatNum(total);
    }

    const totalInput = document.getElementById('id_total_price');
    if (totalInput && syncPriceInput) {
      totalInput.value = formatNum(total);
    }

    const fieldWrapper = document.querySelector('.form-row.field-total_price');
    if (fieldWrapper && syncPriceInput) {
      const readonlyEl = fieldWrapper.querySelector('.readonly');
      if (readonlyEl) {
        readonlyEl.innerText = formatNum(total);
      }
    }

    let liveSpan = document.getElementById('live_total_display');
    if (!liveSpan) {
      const priceFieldRow = document.querySelector('.form-row.field-price .field-box, .form-row.field-price .flex-container');
      if (priceFieldRow) {
        liveSpan = document.createElement('div');
        liveSpan.id = 'live_total_display';
        liveSpan.style.marginTop = '6px';
        liveSpan.style.fontWeight = '600';
        liveSpan.style.color = '#b89c00';
        priceFieldRow.appendChild(liveSpan);
      }
    }
    if (liveSpan) {
      const displayTotal = total > 0 ? total : parseVal('id_price');
      liveSpan.innerText = 'Live Total: ₹' + formatNum(displayTotal);
    }
  }

  function validateFileInput(input) {
    if (!input || !input.files || !input.files.length) return null;
    for (let i = 0; i < input.files.length; i++) {
      const file = input.files[i];
      const dotIdx = file.name.lastIndexOf('.');
      const ext = dotIdx >= 0 ? file.name.slice(dotIdx).toLowerCase() : '';
      if (ext && !ALLOWED_IMAGE_EXTS.includes(ext)) {
        return `Unsupported file "${file.name}". Allowed image types: ${ALLOWED_IMAGE_EXTS.join(', ')}`;
      }
      if (file.size === 0) {
        return `File "${file.name}" is empty (0 bytes).`;
      }
      if (file.size > MAX_IMAGE_BYTES) {
        return `File "${file.name}" exceeds the 15 MB upload limit.`;
      }
    }
    return null;
  }

  function setupUploadAndSubmitProtection() {
    const form = document.getElementById('product_form');
    if (!form) return;

    let isSubmitting = false;
    let lastSubmitter = null;

    form.querySelectorAll('input[type="submit"], button[type="submit"]').forEach(btn => {
      btn.addEventListener('click', function () {
        lastSubmitter = btn;
      });
    });

    form.addEventListener('change', function (e) {
      if (e.target && e.target.type === 'file') {
        const err = validateFileInput(e.target);
        if (err) {
          alert(err);
          e.target.value = '';
        }
      }
    });

    form.addEventListener('submit', function (e) {
      if (isSubmitting) {
        e.preventDefault();
        return false;
      }

      const fileInputs = form.querySelectorAll('input[type="file"]');
      let totalSelectedBytes = 0;
      for (let i = 0; i < fileInputs.length; i++) {
        const err = validateFileInput(fileInputs[i]);
        if (err) {
          e.preventDefault();
          alert(err);
          return false;
        }
        if (fileInputs[i].files) {
          for (let j = 0; j < fileInputs[i].files.length; j++) {
            totalSelectedBytes += fileInputs[i].files[j].size || 0;
          }
        }
      }

      if (totalSelectedBytes > MAX_AGGREGATE_BYTES) {
        e.preventDefault();
        alert('Combined media files exceed the 45 MB upload limit per save. Please upload fewer or smaller images.');
        return false;
      }

      isSubmitting = true;

      // Preserve which submit button was clicked (_save, _continue, _addanother)
      if (lastSubmitter && lastSubmitter.name) {
        const hidden = document.createElement('input');
        hidden.type = 'hidden';
        hidden.name = lastSubmitter.name;
        hidden.value = lastSubmitter.value || 'Save';
        form.appendChild(hidden);
      }

      form.querySelectorAll('input[type="submit"], button[type="submit"]').forEach(btn => {
        btn.disabled = true;
        btn.style.opacity = '0.65';
        btn.style.cursor = 'wait';
      });

      const submitRow = form.querySelector('.submit-row');
      let banner = document.getElementById('product-saving-banner');
      if (submitRow && !banner) {
        banner = document.createElement('span');
        banner.id = 'product-saving-banner';
        banner.style.marginLeft = '12px';
        banner.style.fontWeight = '600';
        banner.style.color = '#b89c00';
        banner.textContent = 'Saving product and uploading media... Please wait.';
        submitRow.appendChild(banner);
      }

      const startTime = Date.now();
      const slowTimer = setInterval(function () {
        if (!isSubmitting || !banner) {
          clearInterval(slowTimer);
          return;
        }
        const elapsed = Math.floor((Date.now() - startTime) / 1000);
        if (elapsed >= 10) {
          banner.textContent = `Uploading on slow connection (${elapsed}s)... Please do not close or click Save again.`;
        }
      }, 1000);

      window.addEventListener('pageshow', function () {
        isSubmitting = false;
        clearInterval(slowTimer);
        form.querySelectorAll('input[type="submit"], button[type="submit"]').forEach(btn => {
          btn.disabled = false;
          btn.style.opacity = '';
          btn.style.cursor = '';
        });
        if (banner) banner.remove();
      }, { once: true });
    });
  }

  function bindInputs() {
    const ids = [
      'id_gold_value',
      'id_silver_value',
      'id_platinum_value',
      'id_stone_value',
      'id_making_charges',
      'id_gst',
      'id_metal_type',
    ];
    ids.forEach(id => {
      const el = document.getElementById(id);
      if (el) {
        el.addEventListener('input', function () { updateTotal(true); });
        el.addEventListener('change', function () { updateTotal(true); });
      }
    });
    updateTotal(false);
    setupUploadAndSubmitProtection();
  }

  document.addEventListener('DOMContentLoaded', function () {
    setTimeout(bindInputs, 150);
  });
})();
