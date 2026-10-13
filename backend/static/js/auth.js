/* Login and register forms (§B12): submit via fetch, field errors from error.details, global errors in the
 * aria-live status region. Requires api.js. */
(function () {
  "use strict";
  const api = window.BandoApi;

  function fieldInputs(form) {
    const map = {};
    for (const input of form.querySelectorAll("input[name]")) map[input.name] = input;
    return map;
  }

  function errorNode(input) {
    const ids = (input.getAttribute("aria-describedby") || "").split(/\s+/);
    for (const id of ids) {
      if (id.endsWith("-error")) return document.getElementById(id);
    }
    return null;
  }

  function setFieldError(input, message) {
    const node = errorNode(input);
    if (message) {
      input.setAttribute("aria-invalid", "true");
      if (node) {
        node.textContent = message;
        node.hidden = false;
      }
    } else {
      input.removeAttribute("aria-invalid");
      if (node) {
        node.textContent = "";
        node.hidden = true;
      }
    }
  }

  function clearErrors(form, status) {
    for (const input of Object.values(fieldInputs(form))) setFieldError(input, "");
    api.hideStatus(status);
  }

  function localCheck(form) {
    const inputs = fieldInputs(form);
    const errors = {};
    for (const [name, input] of Object.entries(inputs)) {
      if (input.validity.valueMissing) errors[name] = "Vui lòng nhập trường này";
      else if (input.validity.typeMismatch) errors[name] = "Email không hợp lệ";
      else if (input.validity.tooShort || input.validity.tooLong || input.validity.patternMismatch) {
        errors[name] = input.getAttribute("data-message") || "Giá trị không hợp lệ";
      }
    }
    if (form.id === "register-form" && inputs.password && !errors.password) {
      const pw = inputs.password.value;
      if (pw.length < 8 || pw.length > 128 || !/[0-9]/.test(pw) || !/[^0-9\s]/.test(pw)) {
        errors.password = "Mật khẩu cần 8–128 ký tự, gồm chữ và số";
      }
    }
    if (form.id === "register-form" && inputs.username && errors.username && !inputs.username.validity.valueMissing) {
      errors.username = "Tên đăng nhập cần 3–32 ký tự, chỉ gồm chữ không dấu, số, dấu _ hoặc dấu .";
    }
    return errors;
  }

  function showErrors(form, status, errors) {
    const inputs = fieldInputs(form);
    let first = null;
    for (const [name, message] of Object.entries(errors)) {
      if (inputs[name]) {
        setFieldError(inputs[name], message);
        if (!first) first = inputs[name];
      }
    }
    api.showStatus(status, "Vui lòng kiểm tra lại các trường được đánh dấu.", "error");
    if (first) first.focus();
  }

  const CONFLICT_FIELDS = { email_taken: "email", username_taken: "username" };

  function handleError(form, status, err) {
    const inputs = fieldInputs(form);
    if (err.code === "validation_error" && Array.isArray(err.details)) {
      const errors = {};
      for (const item of err.details) {
        const loc = Array.isArray(item.loc) ? item.loc : [];
        const field = loc[loc.length - 1];
        if (typeof field === "string" && inputs[field] && !errors[field]) errors[field] = item.msg;
      }
      if (Object.keys(errors).length) {
        showErrors(form, status, errors);
        return;
      }
    }
    const field = CONFLICT_FIELDS[err.code];
    if (field && inputs[field]) {
      setFieldError(inputs[field], err.message);
      inputs[field].focus();
    }
    api.showStatus(status, err.message || "Có lỗi xảy ra. Vui lòng thử lại.", "error");
  }

  function bind(form, buildBody, url) {
    const status = document.getElementById("form-status");
    const button = form.querySelector('button[type="submit"]');
    form.addEventListener("submit", async function (ev) {
      ev.preventDefault();
      clearErrors(form, status);
      const errors = localCheck(form);
      if (Object.keys(errors).length) {
        showErrors(form, status, errors);
        return;
      }
      button.disabled = true;
      try {
        await api.post(url, buildBody(fieldInputs(form)));
        api.showStatus(status, "Thành công. Đang chuyển trang…", "success");
        window.location.assign(form.getAttribute("data-next") || "/play");
      } catch (err) {
        handleError(form, status, err);
        button.disabled = false;
      }
    });
  }

  const loginForm = document.getElementById("login-form");
  if (loginForm) {
    bind(
      loginForm,
      function (f) {
        return { login: f.login.value.trim(), password: f.password.value };
      },
      "/api/auth/login"
    );
  }

  const registerForm = document.getElementById("register-form");
  if (registerForm) {
    bind(
      registerForm,
      function (f) {
        return {
          email: f.email.value.trim(),
          username: f.username.value.trim(),
          display_name: f.display_name.value.trim(),
          password: f.password.value,
        };
      },
      "/api/auth/register"
    );
  }
})();
