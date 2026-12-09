// 搜索和按库筛选。没有这个脚本时页面照样完整，只是不能筛选。
(function () {
  var search = document.querySelector(".search");
  var buttons = Array.prototype.slice.call(document.querySelectorAll(".filter button"));
  var rows = Array.prototype.slice.call(document.querySelectorAll(".row"));
  var groups = Array.prototype.slice.call(document.querySelectorAll(".group"));
  var nothing = document.querySelector(".nothing");
  var upGroup = document.querySelector("details.group-up");
  var upWasOpen = upGroup ? upGroup.open : false;
  var lib = "";
  if (!search) return;

  function apply() {
    var q = search.value.trim().toLowerCase();
    var filtering = q !== "" || lib !== "";
    var shown = 0;
    rows.forEach(function (row) {
      var ok = (!q || row.dataset.name.indexOf(q) !== -1) &&
               (!lib || (" " + row.dataset.libs + " ").indexOf(" " + lib + " ") !== -1);
      row.hidden = !ok;
      if (ok) shown++;
    });
    groups.forEach(function (g) {
      g.hidden = !g.querySelector(".row:not([hidden])");
    });
    // 筛选时把"能下载"分组展开，否则搜到的结果会藏在收起的分组里
    if (upGroup) upGroup.open = filtering ? true : upWasOpen;
    nothing.hidden = shown > 0;
  }

  search.addEventListener("input", apply);
  buttons.forEach(function (b) {
    b.addEventListener("click", function () {
      lib = b.dataset.lib;
      buttons.forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
      apply();
    });
  });
  if (upGroup) upGroup.addEventListener("toggle", function () {
    if (!search.value && !lib) upWasOpen = upGroup.open;
  });
})();
