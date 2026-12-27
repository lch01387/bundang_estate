(function () {
  var PANEL_ID = "complex-naver-map-panel";
  var BACKDROP_ID = "complex-naver-map-backdrop";
  var CANVAS_ID = "complex-naver-map-canvas";
  var DESKTOP_MQ = "(min-width: 76.25em)";

  var sdkPromise = null;
  var activeMap = null;
  var activeCurrent = null;
  var activeItems = [];
  var isExpanded = false;
  var authFailed = false;
  var resizeListenerBound = false;
  var escListenerBound = false;

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function detectComplexRoute() {
    var path = window.location.pathname || "";
    var m = path.match(/^(.*\/complexes\/)([^/]+?)(?:\/index\.html|\/|\.html)?$/);
    if (!m) return null;
    var baseUrl = m[1];
    var rawId = m[2];
    if (!rawId || rawId === "index") return null;
    var usesHtmlExt = /\.html$/.test(path) && !/\/index\.html$/.test(path);
    return {
      baseUrl: baseUrl,
      id: rawId,
      usesHtmlExt: usesHtmlExt,
    };
  }

  function buildComplexHref(route, complexId) {
    return route.baseUrl + encodeURIComponent(complexId) + (route.usesHtmlExt ? ".html" : "/");
  }

  function getNaverSearchUrl(item) {
    return "https://map.naver.com/p/search/" + encodeURIComponent(item.name);
  }

  function loadNaverMapsSdk(clientId) {
    if (window.naver && window.naver.maps) {
      return Promise.resolve(window.naver.maps);
    }
    if (sdkPromise) return sdkPromise;

    sdkPromise = new Promise(function (resolve, reject) {
      window.navermap_authFailure = function () {
        authFailed = true;
        renderFallback("네이버 지도 API 인증에 실패했습니다. (NCP Web 서비스 URL 등록 확인 필요)");
      };

      var script = document.createElement("script");
      script.type = "text/javascript";
      script.async = true;
      script.src =
        "https://oapi.map.naver.com/openapi/v3/maps.js?ncpKeyId=" +
        encodeURIComponent(clientId);
      script.onload = function () {
        if (window.naver && window.naver.maps) {
          resolve(window.naver.maps);
        } else {
          reject(new Error("Naver Maps SDK loaded without window.naver.maps"));
        }
      };
      script.onerror = function () {
        sdkPromise = null;
        reject(new Error("Failed to load Naver Maps SDK"));
      };
      document.head.appendChild(script);
    });

    return sdkPromise;
  }

  function cleanupPanel() {
    document.body.classList.remove("has-complex-map");
    document.body.classList.remove("nmap-modal-open");
    isExpanded = false;
    activeMap = null;
    activeCurrent = null;

    var oldPanel = document.getElementById(PANEL_ID);
    if (oldPanel && oldPanel.parentNode) {
      oldPanel.parentNode.removeChild(oldPanel);
    }
    var oldBackdrop = document.getElementById(BACKDROP_ID);
    if (oldBackdrop && oldBackdrop.parentNode) {
      oldBackdrop.parentNode.removeChild(oldBackdrop);
    }
  }

  function mountPanelPosition(panel) {
    if (!panel) return;
    if (isExpanded) return;

    var isDesktop = window.matchMedia(DESKTOP_MQ).matches;
    var secondaryInner = document.querySelector(".md-sidebar--secondary .md-sidebar__inner");

    if (isDesktop && secondaryInner) {
      panel.classList.remove("is-inline");
      if (panel.parentNode !== secondaryInner) {
        secondaryInner.insertBefore(panel, secondaryInner.firstChild);
      }
      return;
    }

    var contentInner = document.querySelector(".md-content__inner");
    if (!contentInner) return;
    panel.classList.add("is-inline");
    var metaBar = contentInner.querySelector(".complex-meta-bar");
    if (metaBar && metaBar.parentNode) {
      if (panel.previousElementSibling !== metaBar) {
        metaBar.parentNode.insertBefore(panel, metaBar.nextSibling);
      }
    } else {
      var h1 = contentInner.querySelector("h1");
      if (h1 && h1.parentNode) {
        h1.parentNode.insertBefore(panel, h1.nextSibling);
      } else if (panel.parentNode !== contentInner) {
        contentInner.insertBefore(panel, contentInner.firstChild);
      }
    }
  }

  function renderFallback(message) {
    var canvas = document.getElementById(CANVAS_ID);
    if (!canvas) return;
    var linkHtml = activeCurrent
      ? '<a class="nmap-fallback-btn" href="' +
        escapeHtml(getNaverSearchUrl(activeCurrent)) +
        '" target="_blank" rel="noopener">네이버 지도에서 바로 보기 ↗</a>'
      : "";
    canvas.innerHTML =
      '<div class="nmap-fallback">' +
      '<div class="nmap-fallback-msg">' +
      escapeHtml(message) +
      "</div>" +
      linkHtml +
      "</div>";
  }

  function triggerMapResize(recenter) {
    if (!activeMap || !(window.naver && window.naver.maps)) return;
    var center = activeMap.getCenter();
    window.setTimeout(function () {
      if (!activeMap) return;
      window.naver.maps.Event.trigger(activeMap, "resize");
      if (recenter && activeCurrent) {
        activeMap.setCenter(new window.naver.maps.LatLng(activeCurrent.lat, activeCurrent.lng));
      } else if (center) {
        activeMap.setCenter(center);
      }
    }, 60);
  }

  function setExpanded(expand) {
    var panel = document.getElementById(PANEL_ID);
    var backdrop = document.getElementById(BACKDROP_ID);
    if (!panel) return;

    isExpanded = !!expand;
    var btnExpand = panel.querySelector("[data-nmap-action='expand']");

    if (isExpanded) {
      if (!backdrop) {
        backdrop = document.createElement("div");
        backdrop.id = BACKDROP_ID;
        backdrop.className = "nmap-modal-backdrop";
        backdrop.addEventListener("click", function () {
          setExpanded(false);
        });
        document.body.appendChild(backdrop);
      }
      document.body.appendChild(panel);
      panel.classList.remove("is-inline");
      panel.classList.add("is-expanded");
      document.body.classList.add("nmap-modal-open");
      if (btnExpand) btnExpand.textContent = "닫기";
    } else {
      panel.classList.remove("is-expanded");
      document.body.classList.remove("nmap-modal-open");
      if (backdrop && backdrop.parentNode) {
        backdrop.parentNode.removeChild(backdrop);
      }
      mountPanelPosition(panel);
      if (btnExpand) btnExpand.textContent = "확대";
    }
    triggerMapResize(false);
  }

  function focusCurrent() {
    if (!activeMap || !activeCurrent || !(window.naver && window.naver.maps)) return;
    var pos = new window.naver.maps.LatLng(activeCurrent.lat, activeCurrent.lng);
    activeMap.morph(pos, 15);
  }

  function fitAllComplexes() {
    if (!activeMap || !activeItems.length || !(window.naver && window.naver.maps)) return;
    var bounds = new window.naver.maps.LatLngBounds();
    activeItems.forEach(function (item) {
      bounds.extend(new window.naver.maps.LatLng(item.lat, item.lng));
    });
    activeMap.fitBounds(bounds, { top: 28, right: 28, bottom: 28, left: 28 });
  }

  function markerContentHtml(item, isCurrent) {
    var priceTxt = item.price_compact && item.price_compact !== "-" ? item.price_compact : "";
    if (isCurrent) {
      return (
        '<div class="nmap-pin nmap-pin--active" style="--pin-color:' +
        escapeHtml(item.color) +
        ';" title="' +
        escapeHtml(item.name + " (" + item.region + ")") +
        '">' +
        '<span class="nmap-pin-name">' +
        escapeHtml(item.name) +
        "</span>" +
        (priceTxt ? '<span class="nmap-pin-price">' + escapeHtml(priceTxt) + "</span>" : "") +
        "</div>"
      );
    }
    return (
      '<div class="nmap-pin" style="--pin-color:' +
      escapeHtml(item.color) +
      ';" title="' +
      escapeHtml(item.name + " · 클릭 시 단지 페이지로 이동") +
      '">' +
      '<span class="nmap-pin-dot"></span>' +
      '<span class="nmap-pin-name">' +
      escapeHtml(item.name) +
      "</span>" +
      (priceTxt ? '<span class="nmap-pin-price">' + escapeHtml(priceTxt) + "</span>" : "") +
      "</div>"
    );
  }

  function initMapInstance(route, current, items) {
    var canvas = document.getElementById(CANVAS_ID);
    if (!canvas || !(window.naver && window.naver.maps)) return;
    if (authFailed) return;

    canvas.innerHTML = "";
    var nmaps = window.naver.maps;
    var center = new nmaps.LatLng(current.lat, current.lng);

    var map = new nmaps.Map(canvas, {
      center: center,
      zoom: 15,
      minZoom: 10,
      maxZoom: 18,
      zoomControl: true,
      zoomControlOptions: {
        position: nmaps.Position.TOP_RIGHT,
        style: nmaps.ZoomControlStyle.SMALL,
      },
      scaleControl: false,
      mapDataControl: false,
      logoControlOptions: {
        position: nmaps.Position.BOTTOM_LEFT,
      },
    });
    activeMap = map;

    var infoWindow = new nmaps.InfoWindow({
      borderWidth: 0,
      backgroundColor: "transparent",
      disableAnchor: true,
      pixelOffset: new nmaps.Point(0, -8),
    });

    items.forEach(function (item) {
      var isCurrent = item.id === current.id;
      var pos = new nmaps.LatLng(item.lat, item.lng);
      var marker = new nmaps.Marker({
        position: pos,
        map: map,
        zIndex: isCurrent ? 200 : 30,
        icon: {
          content: markerContentHtml(item, isCurrent),
          anchor: new nmaps.Point(isCurrent ? 64 : 52, isCurrent ? 30 : 24),
        },
      });

      nmaps.Event.addListener(marker, "click", function () {
        if (!isCurrent) {
          window.location.href = buildComplexHref(route, item.id);
          return;
        }
        if (infoWindow.getMap()) {
          infoWindow.close();
          return;
        }
        var html =
          '<div class="nmap-info-card">' +
          '<div class="nmap-info-title">' +
          escapeHtml(item.name) +
          "</div>" +
          '<div class="nmap-info-sub">' +
          escapeHtml(item.region + (item.sub_region ? " · " + item.sub_region : "")) +
          (item.area_type ? " · 대표 " + escapeHtml(item.area_type) : "") +
          "</div>" +
          '<div class="nmap-info-prices">매매 <strong>' +
          escapeHtml(item.price_compact || "-") +
          "</strong> / 전세 <strong>" +
          escapeHtml(item.jeonse_compact || "-") +
          "</strong></div>" +
          "</div>";
        infoWindow.setContent(html);
        infoWindow.open(map, marker);
      });
    });

    nmaps.Event.addListener(map, "click", function () {
      if (infoWindow.getMap()) infoWindow.close();
    });

    triggerMapResize(true);
  }

  function buildPanelDom(current, itemsCount) {
    var panel = document.createElement("section");
    panel.id = PANEL_ID;
    panel.className = "nmap-panel";
    panel.setAttribute("aria-label", "단지 위치 네이버 지도");

    var npayLinkHtml = current.naver_url
      ? '<a href="' +
        escapeHtml(current.naver_url) +
        '" target="_blank" rel="noopener">Npay 부동산 ↗</a>'
      : "";

    panel.innerHTML =
      '<div class="nmap-header">' +
      '  <div class="nmap-title">' +
      '    <span class="nmap-title-dot" style="background:' +
      escapeHtml(current.color) +
      ';"></span>' +
      '    <span class="nmap-title-text">단지 위치</span>' +
      "  </div>" +
      '  <div class="nmap-actions">' +
      '    <button type="button" class="nmap-btn" data-nmap-action="current" title="현재 단지로 이동">현재 단지</button>' +
      '    <button type="button" class="nmap-btn" data-nmap-action="all" title="추적 단지 전체 보기">전체 ' +
      itemsCount +
      "</button>" +
      '    <button type="button" class="nmap-btn nmap-btn--primary" data-nmap-action="expand" title="지도 크게 보기">확대</button>' +
      "  </div>" +
      "</div>" +
      '<div id="' +
      CANVAS_ID +
      '" class="nmap-canvas"><div class="nmap-loading">네이버 지도 불러오는 중...</div></div>' +
      '<div class="nmap-footer">' +
      '  <div class="nmap-address" title="' +
      escapeHtml(current.address) +
      '">' +
      escapeHtml(current.address || current.name) +
      "</div>" +
      '  <div class="nmap-links">' +
      '    <a href="' +
      escapeHtml(getNaverSearchUrl(current)) +
      '" target="_blank" rel="noopener">네이버 지도 ↗</a>' +
      npayLinkHtml +
      "  </div>" +
      "</div>";

    panel.addEventListener("click", function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest("[data-nmap-action]") : null;
      if (!btn) return;
      var action = btn.getAttribute("data-nmap-action");
      if (action === "current") {
        focusCurrent();
      } else if (action === "all") {
        fitAllComplexes();
      } else if (action === "expand") {
        setExpanded(!isExpanded);
      }
    });

    return panel;
  }

  function setupComplexMap() {
    var route = detectComplexRoute();
    var items = Array.isArray(window.BUNDANG_COMPLEX_MAP_DATA)
      ? window.BUNDANG_COMPLEX_MAP_DATA
      : [];

    if (!route || !items.length) {
      cleanupPanel();
      return;
    }

    var current = null;
    for (var i = 0; i < items.length; i++) {
      if (items[i].id === route.id) {
        current = items[i];
        break;
      }
    }

    if (!current) {
      cleanupPanel();
      return;
    }

    cleanupPanel();
    activeCurrent = current;
    activeItems = items;
    document.body.classList.add("has-complex-map");

    var panel = buildPanelDom(current, items.length);
    mountPanelPosition(panel);

    if (!resizeListenerBound) {
      resizeListenerBound = true;
      var mq = window.matchMedia(DESKTOP_MQ);
      var onMediaChange = function () {
        var existing = document.getElementById(PANEL_ID);
        if (existing) {
          mountPanelPosition(existing);
          triggerMapResize(false);
        }
      };
      if (mq.addEventListener) {
        mq.addEventListener("change", onMediaChange);
      } else if (mq.addListener) {
        mq.addListener(onMediaChange);
      }
    }

    if (!escListenerBound) {
      escListenerBound = true;
      document.addEventListener("keydown", function (ev) {
        if (ev.key === "Escape" && isExpanded) {
          setExpanded(false);
        }
      });
    }

    var clientId = (window.BUNDANG_NAVER_MAP_KEY || "").trim();
    if (!clientId) {
      renderFallback("네이버 지도 API 키(NAVER_MAP_CLIENT_ID)가 설정되지 않았습니다.");
      return;
    }

    loadNaverMapsSdk(clientId)
      .then(function () {
        initMapInstance(route, current, items);
      })
      .catch(function () {
        renderFallback("네이버 지도를 불러오지 못했습니다. 아래 링크로 바로 열 수 있습니다.");
      });
  }

  if (typeof document$ !== "undefined") {
    document$.subscribe(setupComplexMap);
  } else {
    document.addEventListener("DOMContentLoaded", setupComplexMap);
  }
})();
