/* Optional Leaflet + OpenStreetMap pin-picker and simulated straight-line tracking map. */
globalThis.TwiggyMaps = (() => {
  const CENTERS = {
    Bengaluru: [12.9716, 77.5946],
    Mumbai: [19.076, 72.8777],
    Delhi: [28.6139, 77.209],
    Hyderabad: [17.385, 78.4867],
    Chennai: [13.0827, 80.2707],
    Pune: [18.5204, 73.8567],
  };
  let h, addrMap = null, addrPin = null, trackMap = null, trackLayers = [], trackOrderId = null, trackData = null;

  function hasL() {
    return typeof globalThis.L === "object" && typeof globalThis.L.map === "function";
  }

  function pinIcon(kind, text) {
    return globalThis.L.divIcon({
      className: "tg-map-pin tg-pin-" + kind,
      html: "<span>" + text + "</span>",
      iconSize: [28, 28],
      iconAnchor: [14, 14],
    });
  }

  function tiles(map) {
    globalThis.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);
  }

  function openAddressMap() {
    const box = h.$("addressMap");
    const note = h.$("addressMapNote");
    if (!box || !hasL()) {
      if (note) note.textContent = "Interactive map unavailable; you can still enter optional latitude/longitude manually.";
      return;
    }
    box.hidden = false;
    const city = h.$("savedcity")?.value || h.profile?.().city || "Bengaluru";
    const latRaw = h.$("savedlat")?.value;
    const lngRaw = h.$("savedlng")?.value;
    const hasCoords = latRaw !== "" && lngRaw !== "" && Number.isFinite(Number(latRaw)) && Number.isFinite(Number(lngRaw));
    const center = hasCoords ? [Number(latRaw), Number(lngRaw)] : (CENTERS[city] || CENTERS.Bengaluru);

    if (!addrMap) {
      addrMap = globalThis.L.map(box, { scrollWheelZoom: false }).setView(center, hasCoords ? 14 : 12);
      tiles(addrMap);
      addrMap.on("click", event => setAddressPin(event.latlng.lat, event.latlng.lng));
    } else {
      addrMap.setView(center, hasCoords ? 14 : 12);
    }
    if (hasCoords) placePin(center[0], center[1]);
    else if (addrPin) {
      addrMap.removeLayer(addrPin);
      addrPin = null;
    }
    setTimeout(() => addrMap?.invalidateSize(), 120);
  }

  function placePin(lat, lng) {
    if (!addrMap) return;
    if (!addrPin) {
      addrPin = globalThis.L.marker([lat, lng], { draggable: true, icon: pinIcon("dest", "D") }).addTo(addrMap);
      addrPin.on("dragend", () => {
        const pos = addrPin.getLatLng();
        writeCoords(pos.lat, pos.lng);
      });
    } else {
      addrPin.setLatLng([lat, lng]);
    }
  }

  function writeCoords(lat, lng) {
    if (h.$("savedlat")) h.$("savedlat").value = lat.toFixed(5);
    if (h.$("savedlng")) h.$("savedlng").value = lng.toFixed(5);
    if (h.$("addressMapNote")) {
      h.$("addressMapNote").textContent = "Pin set (" + lat.toFixed(4) + ", " + lng.toFixed(4) + "). ETA uses straight-line distance at 25 km/h.";
    }
  }

  function setAddressPin(lat, lng) {
    placePin(lat, lng);
    writeCoords(lat, lng);
  }

  function clearTrackLayers() {
    if (!trackMap) return;
    for (const layer of trackLayers) trackMap.removeLayer(layer);
    trackLayers = [];
  }

  function riderPoint(start, end, status) {
    if (status === "DELIVERED") return end;
    if (status === "OUT_FOR_DELIVERY") return [(start[0] + end[0]) / 2, (start[1] + end[1]) / 2];
    return start;
  }

  function drawTracking(data, status) {
    const box = h.$("trackingMap");
    const note = h.$("trackingMapNote");
    if (!box || !data || !data.restaurants?.length) return;
    if (status === "CANCELLED" || !hasL()) {
      box.hidden = true;
      if (note) note.hidden = true;
      return;
    }
    box.hidden = false;
    if (note) {
      note.hidden = false;
      note.textContent = "Simulated straight-line delivery path" + (data.delivery.approximate ? " (city-centre fallback)" : "") + ". Not live GPS.";
    }
    const dest = [data.delivery.lat, data.delivery.lng];
    if (!trackMap) {
      trackMap = globalThis.L.map(box, { zoomControl: true, attributionControl: true, scrollWheelZoom: false }).setView(dest, 12);
      tiles(trackMap);
    }
    clearTrackLayers();
    const bounds = [dest];
    const destMarker = globalThis.L.marker(dest, { icon: pinIcon("dest", "D") }).addTo(trackMap).bindTooltip("Delivery spot");
    trackLayers.push(destMarker);

    data.restaurants.forEach((r, idx) => {
      const start = [r.lat, r.lng];
      bounds.push(start);
      const rm = globalThis.L.marker(start, { icon: pinIcon("rest", "R") }).addTo(trackMap).bindTooltip(r.name);
      const line = globalThis.L.polyline([start, dest], { color: "#b93825", weight: 2.5, dashArray: "6 6", opacity: 0.85 }).addTo(trackMap);
      trackLayers.push(rm, line);
      if (idx === 0) {
        const rp = riderPoint(start, dest, status);
        const rider = globalThis.L.marker(rp, { icon: pinIcon("rider", "●") }).addTo(trackMap).bindTooltip("Simulated rider");
        trackLayers.push(rider);
      }
    });
    if (bounds.length > 1) trackMap.fitBounds(bounds, { padding: [22, 22], maxZoom: 14 });
    else trackMap.setView(dest, 13);
    setTimeout(() => trackMap?.invalidateSize(), 120);
  }

  async function updateTracking(orderId, status) {
    if (!orderId || !h?.hasToken?.()) return;
    if (status === "CANCELLED") {
      drawTracking(trackData, status);
      return;
    }
    if (trackOrderId === orderId && trackData) {
      drawTracking(trackData, status);
      return;
    }
    trackOrderId = orderId;
    try {
      const data = await h.api("/api/orders/" + encodeURIComponent(orderId) + "/map");
      if (trackOrderId !== orderId) return;
      trackData = data;
      drawTracking(data, status);
    } catch {
      if (h.$("trackingMap")) h.$("trackingMap").hidden = true;
      if (h.$("trackingMapNote")) h.$("trackingMapNote").hidden = true;
    }
  }

  function reset() {
    trackOrderId = null;
    trackData = null;
    clearTrackLayers();
    if (h?.$("trackingMap")) h.$("trackingMap").hidden = true;
    if (h?.$("trackingMapNote")) h.$("trackingMapNote").hidden = true;
  }

  function init(hooks) {
    h = hooks;
    const citySel = h.$("savedcity");
    if (citySel) {
      citySel.addEventListener("change", () => {
        if (addrMap && h.$("savedlat")?.value === "" && CENTERS[citySel.value]) {
          addrMap.setView(CENTERS[citySel.value], 12);
        }
      });
    }
  }

  return { init, openAddressMap, updateTracking, reset };
})();
