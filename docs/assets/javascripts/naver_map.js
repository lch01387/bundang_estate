(function () {
  var PANEL_ID = "complex-naver-map-panel";
  var BACKDROP_ID = "complex-naver-map-backdrop";
  var CANVAS_ID = "complex-naver-map-canvas";
  var FULL_APP_ID = "full-naver-map-app";
  var FULL_CANVAS_ID = "full-naver-map-canvas";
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
    var siteRoot = baseUrl.replace(/complexes\/$/, "");
    return {
      baseUrl: baseUrl,
      siteRoot: siteRoot,
      id: rawId,
      usesHtmlExt: usesHtmlExt,
    };
  }

  function detectFullMapRoute() {
    var rootEl = document.getElementById(FULL_APP_ID);
    if (!rootEl) return null;
    var path = window.location.pathname || "/";
    var usesHtmlExt = /\.html$/.test(path) && !/\/index\.html$/.test(path);
    var siteRoot = path.replace(/(?:map\/index\.html|map\/|map\.html|index\.html)$/, "");
    if (siteRoot.charAt(siteRoot.length - 1) !== "/") siteRoot += "/";
    return {
      rootEl: rootEl,
      siteRoot: siteRoot,
      usesHtmlExt: usesHtmlExt,
    };
  }

  function buildComplexHref(siteRoot, usesHtmlExt, complexId) {
    return (
      siteRoot +
      "complexes/" +
      encodeURIComponent(complexId) +
      (usesHtmlExt ? ".html" : "/")
    );
  }

  function buildFullMapHref(route) {
    return route.siteRoot + (route.usesHtmlExt ? "index.html" : "");
  }

  function getNaverSearchUrl(item) {
    return "https://map.naver.com/p/search/" + encodeURIComponent(item.name);
  }

  function loadNaverMapsSdk(clientId, onAuthFail) {
    if (window.naver && window.naver.maps) {
      return Promise.resolve(window.naver.maps);
    }
    if (sdkPromise) return sdkPromise;

    sdkPromise = new Promise(function (resolve, reject) {
      window.navermap_authFailure = function () {
        authFailed = true;
        if (typeof onAuthFail === "function") onAuthFail();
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
    document.body.classList.remove("has-full-map");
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
    if (!panel || isExpanded) return;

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

  function renderFallback(canvasId, message, item) {
    var canvas = document.getElementById(canvasId);
    if (!canvas) return;
    var linkHtml = item
      ? '<a class="nmap-fallback-btn" href="' +
        escapeHtml(getNaverSearchUrl(item)) +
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

  function fitItemsOnMap(map, items, padding) {
    if (!map || !items.length || !(window.naver && window.naver.maps)) return;
    if (items.length === 1) {
      map.morph(new window.naver.maps.LatLng(items[0].lat, items[0].lng), 15);
      return;
    }
    var bounds = new window.naver.maps.LatLngBounds();
    items.forEach(function (item) {
      bounds.extend(new window.naver.maps.LatLng(item.lat, item.lng));
    });
    var pad = padding || 32;
    map.fitBounds(bounds, { top: pad, right: pad, bottom: pad, left: pad });
  }

  function markerContentHtml(item, isCurrent, showAuctionTag) {
    var priceTxt = item.price_compact && item.price_compact !== "-" ? item.price_compact : "";
    var aucCount = (item.active_auctions || 0) + (item.pending_auctions || 0);
    var aucBadge =
      showAuctionTag && aucCount > 0
        ? '<span class="nmap-pin-auc" title="경매 진행/대기 ' + aucCount + '건">경' + aucCount + "</span>"
        : "";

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
        aucBadge +
        "</div>"
      );
    }
    return (
      '<div class="nmap-pin" style="--pin-color:' +
      escapeHtml(item.color) +
      ';" title="' +
      escapeHtml(item.name + " (" + item.region + ")") +
      '">' +
      '<span class="nmap-pin-dot"></span>' +
      '<span class="nmap-pin-name">' +
      escapeHtml(item.name) +
      "</span>" +
      (priceTxt ? '<span class="nmap-pin-price">' + escapeHtml(priceTxt) + "</span>" : "") +
      aucBadge +
      "</div>"
    );
  }

  function buildInfoCardHtml(item, detailHref, includeNavBtn) {
    var metaParts = [item.region + (item.sub_region ? " · " + item.sub_region : "")];
    if (item.households) metaParts.push(Number(item.households).toLocaleString() + "세대");
    if (item.completion_date) metaParts.push(item.completion_date);

    var aucHtml = "";
    if ((item.active_auctions || 0) > 0 || (item.pending_auctions || 0) > 0) {
      var parts = [];
      if (item.active_auctions > 0) parts.push("진행 " + item.active_auctions + "건");
      if (item.pending_auctions > 0) parts.push("대기 " + item.pending_auctions + "건");
      aucHtml = '<div class="nmap-info-auc">경매: ' + escapeHtml(parts.join(" · ")) + "</div>";
    }

    var footerHtml = "";
    if (includeNavBtn) {
      footerHtml =
        '<div class="nmap-info-actions">' +
        '  <a class="nmap-info-btn nmap-info-btn--primary" href="' +
        escapeHtml(detailHref) +
        '">단지 추이 보기 →</a>' +
        (item.naver_url
          ? '  <a class="nmap-info-btn" href="' +
            escapeHtml(item.naver_url) +
            '" target="_blank" rel="noopener">N부동산 ↗</a>'
          : "") +
        '  <a class="nmap-info-btn" href="' +
        escapeHtml(getNaverSearchUrl(item)) +
        '" target="_blank" rel="noopener">지도 ↗</a>' +
        "</div>";
    }

    return (
      '<div class="nmap-info-card">' +
      '  <div class="nmap-info-head">' +
      '    <span class="nmap-info-dot" style="background:' +
      escapeHtml(item.color) +
      ';"></span>' +
      '    <span class="nmap-info-title">' +
      escapeHtml(item.name) +
      "</span>" +
      "  </div>" +
      '  <div class="nmap-info-sub">' +
      escapeHtml(metaParts.join(" · ")) +
      "</div>" +
      '  <div class="nmap-info-prices">' +
      (item.area_type ? '<span class="nmap-info-area">대표 ' + escapeHtml(item.area_type) + "</span> " : "") +
      "매매 <strong>" +
      escapeHtml(item.price_compact || "-") +
      "</strong> · 전세 <strong>" +
      escapeHtml(item.jeonse_compact || "-") +
      "</strong></div>" +
      aucHtml +
      footerHtml +
      "</div>"
    );
  }

  /* ============================================================
     MODE 1: Right-sidebar Naver Map widget on complex detail pages
     ============================================================ */
  function initSidebarMap(route, current, items) {
    var canvas = document.getElementById(CANVAS_ID);
    if (!canvas || !(window.naver && window.naver.maps) || authFailed) return;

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
      pixelOffset: new nmaps.Point(0, -10),
    });

    items.forEach(function (item) {
      var isCurrent = item.id === current.id;
      var pos = new nmaps.LatLng(item.lat, item.lng);
      var marker = new nmaps.Marker({
        position: pos,
        map: map,
        zIndex: isCurrent ? 200 : 30,
        icon: {
          content: markerContentHtml(item, isCurrent, false),
          anchor: new nmaps.Point(isCurrent ? 64 : 52, isCurrent ? 30 : 24),
        },
      });

      nmaps.Event.addListener(marker, "click", function () {
        if (!isCurrent) {
          window.location.href = buildComplexHref(route.siteRoot, route.usesHtmlExt, item.id);
          return;
        }
        if (infoWindow.getMap()) {
          infoWindow.close();
          return;
        }
        infoWindow.setContent(buildInfoCardHtml(item, "", false));
        infoWindow.open(map, marker);
      });
    });

    nmaps.Event.addListener(map, "click", function () {
      if (infoWindow.getMap()) infoWindow.close();
    });

    triggerMapResize(true);
  }

  function buildSidebarPanelDom(route, current, itemsCount) {
    var panel = document.createElement("section");
    panel.id = PANEL_ID;
    panel.className = "nmap-panel";
    panel.setAttribute("aria-label", "단지 위치 네이버 지도");

    var npayLinkHtml = current.naver_url
      ? '<a href="' +
        escapeHtml(current.naver_url) +
        '" target="_blank" rel="noopener">N부동산 ↗</a>'
      : "";

    panel.innerHTML =
      '<div class="nmap-header">' +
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
      escapeHtml(buildFullMapHref(route)) +
      '" title="전체 단지 지도를 넓은 화면에서 보기">전체 지도</a>' +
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
        fitItemsOnMap(activeMap, activeItems, 28);
      } else if (action === "expand") {
        setExpanded(!isExpanded);
      }
    });

    return panel;
  }

  function setupSidebarComplexMap(route, items) {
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

    var panel = buildSidebarPanelDom(route, current, items.length);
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
      renderFallback(CANVAS_ID, "네이버 지도 API 키(NAVER_MAP_CLIENT_ID)가 설정되지 않았습니다.", current);
      return;
    }

    loadNaverMapsSdk(clientId, function () {
      renderFallback(
        CANVAS_ID,
        "네이버 지도 API 인증에 실패했습니다. (NCP Web 서비스 URL 등록 확인 필요)",
        current
      );
    })
      .then(function () {
        initSidebarMap(route, current, items);
      })
      .catch(function () {
        renderFallback(
          CANVAS_ID,
          "네이버 지도를 불러오지 못했습니다. 아래 링크로 바로 열 수 있습니다.",
          current
        );
      });
  }

  /* ============================================================
     MODE 2: Dedicated full-width map page (/map/)
     ============================================================ */
  function setupFullMapPage(fullRoute, items) {
    cleanupPanel();
    document.body.classList.add("has-full-map");

    var rootEl = fullRoute.rootEl;
    var regions = [];
    var regionCounts = {};
    var regionColors = {};
    items.forEach(function (item) {
      if (!regionCounts[item.region]) {
        regions.push(item.region);
        regionCounts[item.region] = 0;
        regionColors[item.region] = item.color;
      }
      regionCounts[item.region] += 1;
    });

    var regionChipsHtml =
      '<button type="button" class="fmap-chip is-active" data-fmap-region="ALL">전체 <span>' +
      items.length +
      "</span></button>";
    regions.forEach(function (reg) {
      regionChipsHtml +=
        '<button type="button" class="fmap-chip" data-fmap-region="' +
        escapeHtml(reg) +
        '" style="--chip-color:' +
        escapeHtml(regionColors[reg]) +
        ';">' +
        '<span class="fmap-chip-dot"></span>' +
        escapeHtml(reg) +
        " <span>" +
        regionCounts[reg] +
        "</span></button>";
    });

    rootEl.innerHTML =
      '<div class="fmap-toolbar">' +
      '  <div class="fmap-filter-group" role="group" aria-label="권역 필터">' +
      regionChipsHtml +
      "  </div>" +
      '  <div class="fmap-extra-group">' +
      '    <button type="button" class="fmap-chip fmap-chip--toggle" data-fmap-budget="130000" title="대표 평형 최저가 13억 이하 단지만 표시">13억 이하만</button>' +
      '    <button type="button" class="fmap-chip fmap-chip--toggle" data-fmap-auction="1" title="경매 진행·대기 물건이 있는 단지만 표시">경매 있음</button>' +
      '    <button type="button" class="fmap-btn-reset" data-fmap-reset="1">전체 맞추기</button>' +
      "  </div>" +
      "</div>" +
      '<div class="fmap-workspace">' +
      '  <div class="fmap-map-wrap">' +
      '    <div id="' +
      FULL_CANVAS_ID +
      '" class="fmap-canvas"><div class="nmap-loading">네이버 전체 지도를 불러오는 중...</div></div>' +
      "  </div>" +
      '  <aside class="fmap-list-panel" aria-label="단지 목록">' +
      '    <div class="fmap-list-header">' +
      '      <span>표시 단지 <strong id="fmap-visible-count">' +
      items.length +
      "</strong>곳</span>" +
      '      <span class="fmap-list-hint">클릭 시 지도 이동</span>' +
      "    </div>" +
      '    <div id="fmap-list-body" class="fmap-list-body"></div>' +
      "  </aside>" +
      "</div>";

    var state = {
      region: "ALL",
      maxPrice: null,
      onlyAuction: false,
      selectedId: null,
    };

    var map = null;
    var infoWindow = null;
    var markerById = {};

    function getFilteredItems() {
      return items.filter(function (item) {
        if (state.region !== "ALL" && item.region !== state.region) return false;
        if (state.maxPrice !== null) {
          if (item.sale_min_normal === null || item.sale_min_normal === undefined) return false;
          if (item.sale_min_normal > state.maxPrice) return false;
        }
        if (state.onlyAuction) {
          if ((item.active_auctions || 0) + (item.pending_auctions || 0) <= 0) return false;
        }
        return true;
      });
    }

    function openComplexPopup(item, shouldPan) {
      state.selectedId = item.id;
      highlightListCard(item.id);
      if (!map || !infoWindow || !(window.naver && window.naver.maps)) return;
      var marker = markerById[item.id];
      if (!marker) return;

      Object.keys(markerById).forEach(function (id) {
        var m = markerById[id];
        var it = m.__item;
        var isSel = id === item.id;
        m.setZIndex(isSel ? 220 : 30);
        m.setIcon({
          content: markerContentHtml(it, isSel, true),
          anchor: new window.naver.maps.Point(isSel ? 68 : 56, isSel ? 30 : 24),
        });
      });

      if (shouldPan) {
        map.morph(new window.naver.maps.LatLng(item.lat, item.lng), 15);
      }
      var href = buildComplexHref(fullRoute.siteRoot, fullRoute.usesHtmlExt, item.id);
      infoWindow.setContent(buildInfoCardHtml(item, href, true));
      infoWindow.open(map, marker);
    }

    function highlightListCard(selectedId) {
      var listEl = document.getElementById("fmap-list-body");
      if (!listEl) return;
      var cards = listEl.querySelectorAll(".fmap-card");
      cards.forEach(function (card) {
        var isSel = card.getAttribute("data-complex-id") === selectedId;
        card.classList.toggle("is-selected", isSel);
      });
    }

    function renderList(filtered) {
      var countEl = document.getElementById("fmap-visible-count");
      var listEl = document.getElementById("fmap-list-body");
      if (countEl) countEl.textContent = String(filtered.length);
      if (!listEl) return;

      if (!filtered.length) {
        listEl.innerHTML = '<div class="fmap-empty">조건에 맞는 단지가 없습니다.</div>';
        return;
      }

      var html = "";
      filtered.forEach(function (item) {
        var href = buildComplexHref(fullRoute.siteRoot, fullRoute.usesHtmlExt, item.id);
        var aucTotal = (item.active_auctions || 0) + (item.pending_auctions || 0);
        var aucTag =
          aucTotal > 0
            ? '<span class="fmap-card-auc">경매 ' + aucTotal + "건</span>"
            : "";
        var selCls = state.selectedId === item.id ? " is-selected" : "";
        html +=
          '<div class="fmap-card' +
          selCls +
          '" data-complex-id="' +
          escapeHtml(item.id) +
          '" style="--card-color:' +
          escapeHtml(item.color) +
          ';">' +
          '  <div class="fmap-card-top">' +
          '    <span class="fmap-card-region">' +
          escapeHtml(item.region) +
          "</span>" +
          '    <span class="fmap-card-area">' +
          escapeHtml(item.area_type || "") +
          "</span>" +
          aucTag +
          "  </div>" +
          '  <div class="fmap-card-name">' +
          escapeHtml(item.name) +
          "</div>" +
          '  <div class="fmap-card-bottom">' +
          '    <span class="fmap-card-price">매매 <strong>' +
          escapeHtml(item.price_compact || "-") +
          "</strong> / 전세 " +
          escapeHtml(item.jeonse_compact || "-") +
          "</span>" +
          '    <a class="fmap-card-link" href="' +
          escapeHtml(href) +
          '" data-stop-card="1">상세 →</a>' +
          "  </div>" +
          "</div>";
      });
      listEl.innerHTML = html;
    }

    function applyFilter(fitBoundsAfter) {
      var filtered = getFilteredItems();
      var visibleSet = {};
      filtered.forEach(function (it) {
        visibleSet[it.id] = true;
      });

      if (infoWindow && infoWindow.getMap() && state.selectedId && !visibleSet[state.selectedId]) {
        infoWindow.close();
        state.selectedId = null;
      }

      Object.keys(markerById).forEach(function (id) {
        var marker = markerById[id];
        if (!marker) return;
        marker.setMap(visibleSet[id] ? map : null);
      });

      renderList(filtered);

      if (fitBoundsAfter && map && filtered.length) {
        fitItemsOnMap(map, filtered, 48);
      }
    }

    rootEl.addEventListener("click", function (ev) {
      var target = ev.target;
      if (!target || !target.closest) return;

      if (target.closest("[data-stop-card]")) return;

      var regBtn = target.closest("[data-fmap-region]");
      if (regBtn) {
        state.region = regBtn.getAttribute("data-fmap-region") || "ALL";
        rootEl.querySelectorAll("[data-fmap-region]").forEach(function (b) {
          b.classList.toggle("is-active", b === regBtn);
        });
        applyFilter(true);
        return;
      }

      var budBtn = target.closest("[data-fmap-budget]");
      if (budBtn) {
        var cap = Number(budBtn.getAttribute("data-fmap-budget"));
        state.maxPrice = state.maxPrice === cap ? null : cap;
        budBtn.classList.toggle("is-active", state.maxPrice !== null);
        applyFilter(true);
        return;
      }

      var aucBtn = target.closest("[data-fmap-auction]");
      if (aucBtn) {
        state.onlyAuction = !state.onlyAuction;
        aucBtn.classList.toggle("is-active", state.onlyAuction);
        applyFilter(true);
        return;
      }

      if (target.closest("[data-fmap-reset]")) {
        state.region = "ALL";
        state.maxPrice = null;
        state.onlyAuction = false;
        state.selectedId = null;
        rootEl.querySelectorAll("[data-fmap-region]").forEach(function (b) {
          b.classList.toggle("is-active", b.getAttribute("data-fmap-region") === "ALL");
        });
        rootEl.querySelectorAll(".fmap-chip--toggle").forEach(function (b) {
          b.classList.remove("is-active");
        });
        if (infoWindow && infoWindow.getMap()) infoWindow.close();
        applyFilter(true);
        return;
      }

      var card = target.closest(".fmap-card");
      if (card) {
        var cid = card.getAttribute("data-complex-id");
        for (var i = 0; i < items.length; i++) {
          if (items[i].id === cid) {
            openComplexPopup(items[i], true);
            break;
          }
        }
      }
    });

    renderList(items);

    var clientId = (window.BUNDANG_NAVER_MAP_KEY || "").trim();
    if (!clientId) {
      renderFallback(FULL_CANVAS_ID, "네이버 지도 API 키(NAVER_MAP_CLIENT_ID)가 설정되지 않았습니다.", items[0]);
      return;
    }

    loadNaverMapsSdk(clientId, function () {
      renderFallback(
        FULL_CANVAS_ID,
        "네이버 지도 API 인증에 실패했습니다. (NCP Web 서비스 URL 등록 확인 필요)",
        items[0]
      );
    })
      .then(function () {
        var canvas = document.getElementById(FULL_CANVAS_ID);
        if (!canvas || !(window.naver && window.naver.maps) || authFailed) return;

        canvas.innerHTML = "";
        var nmaps = window.naver.maps;
        map = new nmaps.Map(canvas, {
          center: new nmaps.LatLng(37.415, 127.12),
          zoom: 12,
          minZoom: 10,
          maxZoom: 18,
          zoomControl: true,
          zoomControlOptions: {
            position: nmaps.Position.TOP_RIGHT,
            style: nmaps.ZoomControlStyle.LARGE,
          },
          mapTypeControl: true,
          mapTypeControlOptions: {
            position: nmaps.Position.TOP_LEFT,
          },
          scaleControl: true,
          mapDataControl: false,
          logoControlOptions: {
            position: nmaps.Position.BOTTOM_LEFT,
          },
        });
        activeMap = map;

        infoWindow = new nmaps.InfoWindow({
          borderWidth: 0,
          backgroundColor: "transparent",
          disableAnchor: true,
          pixelOffset: new nmaps.Point(0, -10),
        });

        items.forEach(function (item) {
          var marker = new nmaps.Marker({
            position: new nmaps.LatLng(item.lat, item.lng),
            map: map,
            zIndex: 30,
            icon: {
              content: markerContentHtml(item, false, true),
              anchor: new nmaps.Point(56, 24),
            },
          });
          marker.__item = item;
          markerById[item.id] = marker;

          nmaps.Event.addListener(marker, "click", function () {
            openComplexPopup(item, false);
          });
        });

        nmaps.Event.addListener(map, "click", function () {
          if (infoWindow && infoWindow.getMap()) infoWindow.close();
          state.selectedId = null;
          highlightListCard(null);
          Object.keys(markerById).forEach(function (id) {
            var m = markerById[id];
            m.setZIndex(30);
            m.setIcon({
              content: markerContentHtml(m.__item, false, true),
              anchor: new nmaps.Point(56, 24),
            });
          });
        });

        window.setTimeout(function () {
          nmaps.Event.trigger(map, "resize");
          fitItemsOnMap(map, items, 48);
        }, 80);
      })
      .catch(function () {
        renderFallback(FULL_CANVAS_ID, "네이버 지도를 불러오지 못했습니다.", items[0]);
      });
  }

  function bootstrap() {
    var items = Array.isArray(window.BUNDANG_COMPLEX_MAP_DATA)
      ? window.BUNDANG_COMPLEX_MAP_DATA
      : [];
    if (!items.length) {
      cleanupPanel();
      return;
    }

    var fullRoute = detectFullMapRoute();
    if (fullRoute) {
      setupFullMapPage(fullRoute, items);
      return;
    }

    var complexRoute = detectComplexRoute();
    if (complexRoute) {
      setupSidebarComplexMap(complexRoute, items);
      return;
    }

    cleanupPanel();
  }

  if (typeof document$ !== "undefined") {
    document$.subscribe(bootstrap);
  } else {
    document.addEventListener("DOMContentLoaded", bootstrap);
  }
})();
