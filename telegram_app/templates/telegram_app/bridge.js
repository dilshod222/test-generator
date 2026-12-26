(function () {
  var tg = window.Telegram && window.Telegram.WebApp;
  if (!tg) return;
  tg.ready();
  tg.expand();
  if (tg.isVersionAtLeast("7.7")) tg.disableVerticalSwipes();

  // Fayl brauzerga tushmaydi: bot uni chatga xabar qilib yuboradi.
  function openFile(url) {
    var failed = "Faylni yuborib bo‘lmadi. Botni qayta oching.";
    fetch("/telegram/send/", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: "path=" + encodeURIComponent(url.pathname + url.search)
    }).then(function (response) { return response.json(); })
      .then(function (data) { tg.showAlert(data.message || data.error || failed); })
      .catch(function () { tg.showAlert(failed); });
  }
  function isFile(url) {
    return url.origin === location.origin && url.pathname.indexOf("/api/") === 0;
  }
  document.addEventListener("click", function (event) {
    var anchor = event.target.closest && event.target.closest("a[href]");
    if (!anchor) return;
    var url = new URL(anchor.href, location.href);
    if (!isFile(url)) return;
    event.preventDefault();
    openFile(url);
  }, true);
  var nativeOpen = window.open;
  window.open = function (target) {
    var url = new URL(target, location.href);
    if (!isFile(url)) return nativeOpen.apply(window, arguments);
    openFile(url);
    return null;
  };

  // Telegram'ning "orqaga" tugmasi.
  function update() {
    if (/^\/dashboard\/?$/.test(location.pathname)) tg.BackButton.hide();
    else tg.BackButton.show();
  }
  if (tg.isVersionAtLeast("6.1")) {
    tg.BackButton.onClick(function () { history.back(); });
    ["pushState", "replaceState"].forEach(function (name) {
      var original = history[name];
      history[name] = function () { original.apply(history, arguments); update(); };
    });
    window.addEventListener("popstate", update);
    update();
  }
})();
