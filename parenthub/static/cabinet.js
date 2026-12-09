"use strict";

document.querySelectorAll("[data-cabinet-dialog]").forEach((link) => {
  const dialog = document.getElementById(link.dataset.cabinetDialog);
  if (!dialog || typeof dialog.showModal !== "function") return;
  link.addEventListener("click", (event) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    dialog.showModal();
  });
  dialog.addEventListener("close", () => link.focus());
});

const uploadForm = document.querySelector("[data-cabinet-upload]");
if (uploadForm) {
  const progress = uploadForm.querySelector("progress");
  const progressPanel = uploadForm.querySelector("[data-upload-progress]");
  const status = uploadForm.querySelector("[data-upload-status]");
  const error = uploadForm.querySelector("[data-upload-error]");
  const submit = uploadForm.querySelector("[type=submit]");

  function showError(message) {
    error.textContent = message;
    error.hidden = false;
  }

  uploadForm.addEventListener("submit", (event) => {
    if (submit.disabled) {
      event.preventDefault();
      return;
    }
    if (![...uploadForm.querySelectorAll("[type=file]")].some((input) => input.files.length)) return;
    event.preventDefault();
    const body = new FormData(uploadForm);
    const transfer = new XMLHttpRequest();
    const finish = (message) => {
      submit.disabled = false;
      progressPanel.hidden = true;
      status.textContent = "";
      showError(message);
    };
    transfer.open("POST", location.href);
    transfer.timeout = 180000;
    transfer.upload.addEventListener("progress", (update) => {
      if (update.lengthComputable) progress.value = 100 * update.loaded / update.total;
    });
    transfer.upload.addEventListener("load", () => {
      progress.removeAttribute("value");
      status.textContent = "Saving to Google Drive…";
    });
    transfer.addEventListener("load", () => {
      if (transfer.status === 200 && transfer.responseURL !== location.href.split("#")[0]) {
        location.assign(transfer.responseURL);
        return;
      }
      const response = new DOMParser().parseFromString(transfer.responseText, "text/html");
      const message = response.querySelector('[role="alert"]:not([hidden])');
      finish(message?.textContent.trim() || "The upload could not be saved. Check your records before retrying.");
    });
    transfer.addEventListener("error", () => finish("Connection interrupted. Check your records before retrying."));
    transfer.addEventListener("timeout", () => finish("Upload timed out. Check your records before retrying."));
    submit.disabled = true;
    error.hidden = true;
    progress.removeAttribute("value");
    progressPanel.hidden = false;
    status.textContent = "Uploading…";
    transfer.send(body);
  });

  const config = document.getElementById("cabinet-picker");
  if (config) {
    const pickerReady = new Promise((resolve, reject) => {
      if (!window.gapi) {
        reject(new Error("Picker unavailable"));
        return;
      }
      gapi.load("picker", {callback: resolve, onerror: reject, timeout: 10000, ontimeout: reject});
    });
    pickerReady.catch(() => {});
    uploadForm.querySelectorAll("[data-picker-slot]").forEach((button) => {
      button.addEventListener("click", async () => {
        button.disabled = true;
        try {
          await pickerReady;
          const body = new URLSearchParams({csrf_token: uploadForm.elements.csrf_token.value});
          const response = await fetch(config.dataset.tokenUrl, {method: "POST", body, cache: "no-store"});
          if (!response.ok) throw new Error("Drive unavailable");
          const authorization = await response.json();
          const api = google.picker;
          const view = new api.DocsView().setMode(api.DocsViewMode.LIST)
            .setMimeTypes("application/pdf,image/png,image/jpeg");
          const builder = new api.PickerBuilder().addView(view)
            .setDeveloperKey(config.dataset.key).setAppId(config.dataset.project)
            .setOrigin(location.origin).setOAuthToken(authorization.access_token)
            .setCallback((result) => {
              if (result.action === api.Action.PICKED && result.docs?.length) {
                const selected = result.docs[0];
                const field = uploadForm.elements[button.dataset.pickerSlot + "_existing"];
                if (![...field.options].some((option) => option.value === selected.id)) {
                  field.add(new Option(selected.name || "Selected Drive file", selected.id));
                }
                field.value = selected.id;
                uploadForm.elements[button.dataset.pickerSlot].value = "";
              }
              if ([api.Action.PICKED, api.Action.CANCEL].includes(result.action)) {
                selection.dispose();
                button.disabled = false;
                button.focus();
              }
            });
          const pickerUrl = builder.toUri();
          if (pickerUrl.includes(authorization.access_token) ||
              pickerUrl.includes(encodeURIComponent(authorization.access_token))) {
            throw new Error("Picker requires a URL credential");
          }
          const selection = builder.build();
          selection.setVisible(true);
        } catch {
          showError("Google Picker could not open. Check your Drive connection or upload a local copy.");
          button.disabled = false;
        }
      });
    });
  }
}
