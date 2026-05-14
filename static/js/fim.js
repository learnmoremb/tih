/* FIM Monitor — WebSocket live feed */
(function () {
  const wsProto = location.protocol === 'https:' ? 'wss' : 'ws';
  const statusEl = document.getElementById('ws-status');

  function setStatus(state, label) {
    if (!statusEl) return;
    statusEl.className = 'ws-pill ' + state;
    statusEl.innerHTML = '<div class="dot"></div>' + label;
  }

  setStatus('', 'Connecting…');

  let ws;
  function connect() {
    ws = new WebSocket(wsProto + '://' + location.host + '/ws/alerts/');

    ws.onopen = () => setStatus('live', 'Live');
    ws.onclose = () => {
      setStatus('disconnected', 'Disconnected');
      setTimeout(connect, 5000);   // auto-reconnect
    };
    ws.onerror = () => ws.close();

    ws.onmessage = (msg) => {
      let ev;
      try { ev = JSON.parse(msg.data); } catch { return; }

      const feed = document.getElementById('live-feed');
      if (!feed) return;

      const empty = feed.querySelector('.feed-empty');
      if (empty) empty.remove();

      const t = new Date(ev.timestamp);
      const time = t.toTimeString().slice(0, 8);

      const sevMap = { critical: 'sev-critical', high: 'sev-high', medium: 'sev-medium', low: 'sev-low' };
      const evMap  = { created: 'ev-created', modified: 'ev-modified', deleted: 'ev-deleted', moved: 'ev-moved' };
      const sevClass = sevMap[ev.severity]  || 'sev-low';
      const evClass  = evMap[ev.event_type] || '';

      const row = document.createElement('div');
      row.className = 'feed-row';
      row.innerHTML =
        '<span class="feed-time">' + time + '</span>' +
        '<span class="feed-type"><span class="ev ' + evClass + '">' + ev.event_type + '</span></span>' +
        '<span class="feed-path" title="' + ev.file_path + '">' + ev.file_path + '</span>' +
        '<span class="feed-sev"><span class="sev ' + sevClass + '">' + ev.severity + '</span></span>';

      feed.prepend(row);
      if (feed.children.length > 80) feed.lastChild.remove();

      if (ev.is_malicious) {
        const counter = document.getElementById('alert-count');
        if (counter) {
          const n = (parseInt(counter.textContent) || 0) + 1;
          counter.textContent = n;
          const btn = counter.closest('.btn');
          if (btn) btn.style.display = '';
        }
      }
    };
  }

  connect();
})();
