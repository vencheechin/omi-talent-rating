// Admin settings (CEO / COO): reviewer name visibility per reviewer group.
import { t } from "../i18n.js?v=2eb1fec72ff3";
import { get, put } from "../api.js?v=2eb1fec72ff3";
import { esc, toast, errMsg } from "../ui.js?v=2eb1fec72ff3";

const GROUPS = ["PEER", "DIRECT_REPORT", "MANAGER"];

export async function renderSettings(main, _args, ctx) {
  const s = await get("/api/settings");
  main.innerHTML = `
    <div class="page-head"><div><h1>${esc(t("settings.title"))}</h1></div></div>
    <section class="card"><h2>${esc(t("settings.anon_title"))}</h2>
      <p class="muted">${esc(t("settings.anon_sub"))}</p>
      <table class="tbl set-tbl"><thead><tr><th>${esc(t("settings.group"))}</th><th>${esc(t("settings.shown_as"))}</th></tr></thead><tbody>
      ${GROUPS.map((g) => `<tr><td><b>${esc(t("settings.grp." + g))}</b><small class="sub">${esc(t("reviewer." + g))}</small></td>
        <td><div class="seg-ctl" role="radiogroup" aria-label="${esc(t("settings.grp." + g))}">
          ${[false, true].map((anon) => `<button type="button" data-g="${g}" data-anon="${anon}" class="${s.anonymous[g] === anon ? "on" : ""}"
            aria-pressed="${s.anonymous[g] === anon}"${s.can_edit ? "" : " disabled"}>${esc(t(anon ? "settings.anonymous" : "settings.named"))}</button>`).join("")}
        </div></td></tr>`).join("")}
      </tbody></table>
      <p class="note">${esc(t("settings.anon_note"))}</p>
      ${s.can_edit ? "" : `<p class="muted">${esc(t("settings.read_only"))}</p>`}
    </section>`;
  main.querySelectorAll("[data-g]").forEach((b) => b.onclick = async () => {
    try {
      await put("/api/settings", { anonymous: { [b.dataset.g]: b.dataset.anon === "true" } });
      await ctx.refreshMeta();     // the assessment form shows the current rule
      toast(t("settings.saved"));
      renderSettings(main, _args, ctx);
    } catch (e) { toast(errMsg(e), "err"); }
  });
}
