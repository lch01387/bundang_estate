(function () {
  var REGION_KEY_MAP = {
    "구성남": "guseongnam",
    "분당": "bundang",
    "수지": "suji",
    "송파": "songpa",
    "잠실": "jamsil",
  };

  function tagSidebarRegions() {
    var sections = document.querySelectorAll(".md-nav--primary .md-nav__item--section");
    sections.forEach(function (sec) {
      var label = sec.querySelector(":scope > .md-nav__link");
      if (!label) return;
      var text = (label.textContent || "").trim();
      var key = REGION_KEY_MAP[text];
      if (key) {
        sec.setAttribute("data-region-key", key);
      }
    });
  }

  if (typeof document$ !== "undefined") {
    document$.subscribe(tagSidebarRegions);
  } else {
    document.addEventListener("DOMContentLoaded", tagSidebarRegions);
  }
})();
