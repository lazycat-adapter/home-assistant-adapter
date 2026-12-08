const pending = ctx.flow.get("ha.pending");
if (!pending || !ctx.safe_uid || ctx.status !== 200) return;
let step;
try { step = ctx.body.getJSON(); } catch { return; }
if (!step || !Array.isArray(step.handler) || step.handler[0] !== "homeassistant" ||
    (step.errors && Object.keys(step.errors).length)) return;
// HA answers invalid passwords with HTTP 200. A completed flow or an
// MFA challenge confirms the primary password; MFA stays in HA's hands.
const challenge = step.type === "form" && ["mfa", "select_mfa_module"].includes(step.step_id);
if (step.type === "create_entry" || challenge) ctx.persist.set("ha.login", pending);
