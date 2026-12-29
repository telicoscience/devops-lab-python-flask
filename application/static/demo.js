(function () {
  "use strict";
  var dataNode = document.getElementById("demo-fixture");
  if (!dataNode) {
    return;
  }
  var fixture = JSON.parse(dataNode.textContent);
  var frames = fixture.frames || [];
  var total = frames.length - 1;
  var index = 0;
  var timer = null;

  var playBtn = document.getElementById("btn-play");
  var pauseBtn = document.getElementById("btn-pause");
  var stepBtn = document.getElementById("btn-step");
  var resetBtn = document.getElementById("btn-reset");
  var statusEl = document.getElementById("replay-status");
  var healthEl = document.getElementById("demo-health");
  var timeEl = document.getElementById("demo-time");
  var availEl = document.getElementById("demo-availability");
  var succEl = document.getElementById("demo-successes");
  var covEl = document.getElementById("demo-coverage");
  var expEl = document.getElementById("demo-expected");
  var p95El = document.getElementById("demo-p95");
  var chartEl = document.getElementById("demo-chart");
  var summaryEl = document.getElementById("demo-table-summary");
  var rowsEl = document.getElementById("demo-rows");
  var incEl = document.getElementById("demo-incidents");
  var notifEl = document.getElementById("demo-notifications");

  function pct(value) {
    return value === null ? "No data" : (value * 100).toFixed(1) + "%";
  }

  function clear(node) {
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  function render(pos) {
    var frame = frames[pos];
    if (!frame) {
      return;
    }
    index = pos;
    const lesson = [
      'Ready when you are. No checks run against a real service.',
      'A successful response gives us a starting point.',
      'First timeout. Record the failure time but wait for confirmation.',
      'Two timeouts. The service is suspect. A brief disruption may still clear.',
      'Third consecutive failure. Open one incident now. Detection is later than the first failure.',
      'Another timeout extends the existing incident without a second opening.',
      'One successful check. The incident stays open until recovery is confirmed.',
      'Two successes confirm recovery.'
    ];
    let explanation = lesson[index];
    if (index === total) {
      explanation += ' ' + frame.successes + '/' + frame.observed +
        ' succeeded (' + pct(frame.availability) + '). All ' + frame.observed +
        '/' + frame.expected + ' were observed (' + pct(frame.coverage) +
        ' coverage). Successful p95: ' + frame.p95_ms + ' ms. ' +
        frame.incidents[0].duration_s + ' s from first failure to recovery. ' +
        frame.notifications.length + ' simulated notifications.';
    }
    document.getElementById('lesson').textContent = explanation;
    document.querySelectorAll('#steps span').forEach((step, i) => {
      const point = frame.samples[i];
      step.className = !point ? '' : point.ms === null ? 'bad' : 'ok';
      step.textContent = (i + 1) + (!point ? '' : point.ms === null ? ' ×' : ' ✓');
    });
    statusEl.textContent = "Step " + frame.step + " of " + total + " · " + frame.label;
    healthEl.textContent = frame.health.charAt(0).toUpperCase() + frame.health.slice(1);
    healthEl.className = "health health-" + frame.health;
    timeEl.textContent = frame.time;
    availEl.textContent = pct(frame.availability);
    succEl.textContent = frame.successes + " of " + frame.observed + " successful";
    covEl.textContent = pct(frame.coverage);
    expEl.textContent = frame.observed + " of " + frame.expected + " expected";
    p95El.textContent = frame.p95_ms === null ? "No data" : frame.p95_ms + " ms";

    clear(chartEl);
    var peak = 1;
    frame.samples.forEach(function (s) {
      if (s.ms !== null && s.ms > peak) {
        peak = s.ms;
      }
    });
    frame.samples.forEach(function (s) {
      var bar = document.createElement("i");
      bar.className = s.ms === null ? "bar failed" : "bar";
      bar.style.height = s.ms === null ? "18%" : Math.max(8, Math.round((s.ms * 100) / peak)) + "%";
      chartEl.appendChild(bar);
    });

    summaryEl.textContent = "View " + frame.samples.length + " checks as a table";
    clear(rowsEl);
    frame.samples.forEach(function (s) {
      var tr = document.createElement("tr");
      var tdTime = document.createElement("td");
      tdTime.textContent = s.time;
      var tdResp = document.createElement("td");
      tdResp.textContent = s.ms === null ? "Failed" : s.ms + " ms";
      var tdReason = document.createElement("td");
      tdReason.textContent = s.reason;
      tr.appendChild(tdTime);
      tr.appendChild(tdResp);
      tr.appendChild(tdReason);
      rowsEl.appendChild(tr);
    });

    clear(incEl);
    if (!frame.incidents.length) {
      var emptyInc = document.createElement("li");
      emptyInc.textContent = "No incidents yet.";
      incEl.appendChild(emptyInc);
    } else {
      frame.incidents.forEach(function (item) {
        var li = document.createElement("li");
        var tail = item.resolved
          ? "Resolved " + item.resolved + " (" + item.duration_s + " s)"
          : "Still open";
        li.textContent = "First failure " + item.first_failure + " · Detected " + item.detected + " · " + tail;
        incEl.appendChild(li);
      });
    }

    clear(notifEl);
    if (!frame.notifications.length) {
      var emptyNotif = document.createElement("li");
      emptyNotif.textContent = "No simulated notifications yet.";
      notifEl.appendChild(emptyNotif);
    } else {
      frame.notifications.forEach(function (item) {
        var li = document.createElement("li");
        li.textContent = "[" + item.channel + "] " + item.event + " at " + item.at;
        notifEl.appendChild(li);
      });
    }

    var playing = timer !== null;
    const focused = document.activeElement;
    playBtn.disabled = playing || index >= total;
    pauseBtn.disabled = !playing;
    stepBtn.disabled = playing || index >= total;
    if (focused && focused.disabled) {
      (playing ? pauseBtn : index >= total ? resetBtn : playBtn).focus();
    }
  }

  function stop() {
    if (timer !== null) {
      window.clearInterval(timer);
      timer = null;
    }
    render(index);
  }

  playBtn.addEventListener("click", function () {
    if (timer !== null) {
      return;
    }
    if (index >= total) {
      index = 0;
    }
    timer = window.setInterval(function () {
      if (index >= total) {
        stop();
        return;
      }
      render(index + 1);
      if (index >= total) {
        stop();
      }
    }, 850);
    render(index + 1);
    if (index >= total) {
      stop();
    }
  });

  pauseBtn.addEventListener("click", stop);

  stepBtn.addEventListener("click", function () {
    if (index < total) {
      render(index + 1);
    }
  });

  resetBtn.addEventListener("click", function () {
    stop();
    render(0);
  });

  render(0);
})();
