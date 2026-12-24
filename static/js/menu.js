// قايمة الحساب في الهيدر (<details data-menu>): تتقفل لما تضغط برّه أو تدوس Esc.
// من غير الملف ده القايمة شغالة برضه، بس بتتقفل بالضغط على الزرار بس.
(function () {
  "use strict";
  function closeAll(except) {
    document.querySelectorAll("details[data-menu][open]").forEach(function (menu) {
      if (menu !== except) menu.removeAttribute("open");
    });
  }
  document.addEventListener("click", function (event) {
    closeAll(event.target.closest("details[data-menu]"));
  });
  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape") return;
    var open = document.querySelector("details[data-menu][open]");
    if (open) {
      open.removeAttribute("open");
      open.querySelector("summary").focus();
    }
  });
})();
