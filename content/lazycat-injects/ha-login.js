// Bind only the built-in password step of the local HA web client.
(() => {
  if (!ctx.safe_uid || location.pathname !== "/auth/authorize") return;
  const query = new URLSearchParams(location.search);
  if (query.get("client_id") !== location.origin + "/") return;
  try {
    if (new URL(query.get("redirect_uri")).origin !== location.origin) return;
  } catch {
    return;
  }

  const persist = ctx.persist;
  const handled = new WeakSet();
  async function attach() {
    const flow = document.querySelector("ha-auth-flow");
    const step = flow?.step;
    if (step?.handler?.[0] !== "homeassistant" || step.step_id !== "init" ||
        !/^[a-f0-9]{32}$/.test(step.flow_id)) return;
    const form = flow.querySelector("form");
    const user = form?.querySelector('input[name="username"]');
    const pass = form?.querySelector('input[name="password"]');
    if (!user || !pass || handled.has(pass)) return;
    handled.add(pass);
    const tools = document.createElement("div");
    // Tie the controls to this step: HA replaces ha-auth-form at the MFA prompt.
    pass.closest("ha-auth-form").append(tools);
    const notice = document.createElement("span");
    notice.setAttribute("role", "status");
    function button(label, callback) {
      const element = document.createElement("button");
      element.type = "button";
      element.textContent = label;
      element.addEventListener("click", async () => {
        try { await callback(); }
        catch { notice.textContent = "懒猫登录设置暂不可用，可继续正常登录。"; }
      });
      tools.append(element);
      return element;
    }
    button("记住此账号并登录", async () => {
      if (!user.value || !pass.value || !form.reportValidity()) return;
      // Only a short-lived flow ID crosses into storage before HA verifies the password.
      await persist.set("ha.remember", {id: step.flow_id, until: Date.now() + 60000});
      if (pass.isConnected && flow.step?.flow_id === step.flow_id) form.requestSubmit();
    });
    const forget = button("忘记已保存的账号", async () => {
      await persist.del("ha.remember");
      await persist.del("ha.login");
      for (const input of [user, pass]) setInput(input, "");
      forget.hidden = true;
      notice.textContent = "已清除当前懒猫用户保存的登录信息。";
    });
    forget.hidden = true;
    tools.append(notice);
    const saved = await persist.get("ha.login");
    if (!saved || !pass.isConnected) return;
    forget.hidden = false;
    if (!user.value && !pass.value && !Object.keys(step.errors || {}).length) {
      setInput(user, saved.username);
      setInput(pass, saved.password);
    }
  }
  function setInput(input, value) {
    input.value = value;
    input.dispatchEvent(new Event("input", {bubbles: true, composed: true}));
  }
  function refresh() { attach().catch(() => {}); }
  new MutationObserver(refresh).observe(document.documentElement, {childList: true, subtree: true});
  refresh();
})();
