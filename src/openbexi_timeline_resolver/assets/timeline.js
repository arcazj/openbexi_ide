// Adapted from the MIT OpenBEXI conflict resolver and Gantt planning views.
// Draw from committed server times. A drag opens a proposal for the operator.
let libraries;
function script(path) {
  return new Promise((resolve, reject) => {
    const tag = document.createElement("script");
    tag.src = path;
    tag.onload = resolve;
    tag.onerror = reject;
    document.head.append(tag);
  });
}
export async function timeline(element, onSelect, onMove) {
  libraries ??= script("/workspace/three.min.js").then(() =>
    script("/workspace/DragControls.js"),
  );
  await libraries;
  const T = window.THREE;
  const canvas = document.createElement("canvas");
  let renderer;
  try {
    renderer = new T.WebGLRenderer({ canvas, antialias: true });
  } catch {
    element.textContent =
      "Timeline graphics unavailable. The schedule table is available below.";
    return { draw() {} };
  }
  const labels = document.createElement("div");
  labels.className = "axis-labels";
  element.replaceChildren(labels, canvas);
  const scene = new T.Scene(),
    camera = new T.OrthographicCamera(0, 1, 1, 0, -5, 5);
  camera.position.z = 2;
  scene.background = new T.Color(0xf2f6fa);
  let drag,
    objects = [],
    width = 1,
    origin = 0,
    span = 1,
    signature = "",
    dragged = false;
  function draw(rows, hours, fit, today, snap, writable, dateRange) {
    const events = rows.filter(
      (r) => !["Cancelled", "Missed", "Revoked"].includes(r.state),
    );
    width = Math.max(320, element.clientWidth);
    const key = JSON.stringify([
      events.map((r) => [r.id, r.revision]),
      width,
      hours,
      fit,
      today,
      snap,
      writable,
      dateRange,
      Math.floor(Date.now() / 60000),
    ]);
    if (key === signature) return;
    signature = key;
    if (drag) drag.dispose();
    for (const child of [...scene.children]) {
      scene.remove(child);
      child.geometry.dispose();
      child.material.dispose();
    }
    objects = [];
    labels.replaceChildren();
    const now = Date.now(),
      hour = 3600000;
    origin =
      Math.floor(
        (today ? now : Math.min(now, ...events.map((r) => r.start))) / hour,
      ) * hour;
    span = hours * hour;
    if (fit && events.length) {
      origin = Math.min(...events.map((r) => r.start)) - 60000;
      span = Math.max(
        600000,
        Math.max(...events.map((r) => r.end)) - origin + 60000,
      );
    }
    const lanes = new Map();
    if (dateRange) {
      origin = dateRange[0];
      span = dateRange[1] - origin;
    }
    for (const row of [...events].sort((a, b) => a.start - b.start)) {
      const group = lanes.get(row.satellite) || [];
      let index = group.findIndex((end) => end <= row.start);
      if (index < 0) index = group.length;
      group[index] = row.end;
      lanes.set(row.satellite, group);
    }
    const height = Math.max(
      65,
      [...lanes.values()].reduce((n, group) => n + group.length * 30 + 12, 0),
    );
    renderer.setSize(width, height, false);
    camera.right = width;
    camera.top = height;
    camera.updateProjectionMatrix();
    const x = (t) => ((t - origin) / span) * width;
    function rect(left, y, w, h, color) {
      const obj = new T.Mesh(
        new T.PlaneGeometry(Math.max(w, 1), h),
        new T.MeshBasicMaterial({ color }),
      );
      obj.position.set(left + w / 2, y, 0);
      scene.add(obj);
      return obj;
    }
    for (let i = 0; i <= 6; i++) {
      rect((i * width) / 6, height / 2, 1, height, 0xd3dde7);
      const label = document.createElement("span");
      label.textContent = new Date(origin + (span * i) / 6)
        .toISOString()
        .slice(5, 16)
        .replace("T", " ");
      labels.append(label);
    }
    let base = height - 16;
    for (const [satellite, group] of lanes) {
      const ends = [];
      for (const row of events
        .filter((r) => r.satellite === satellite)
        .sort((a, b) => a.start - b.start)) {
        let lane = ends.findIndex((end) => end <= row.start);
        if (lane < 0) lane = ends.length;
        ends[lane] = row.end;
        const y = base - lane * 30;
        if (row.tolerance)
          rect(
            x(row.earliest),
            y - 9,
            x(row.latest) - x(row.earliest),
            2,
            0xd59a43,
          );
        const colors = {
          Running: 0x087d70,
          FINISHED: 0x5c7566,
          Conflict: 0xb24934,
          Uncertain: 0xb24934,
        };
        const obj = rect(
          x(row.start),
          y,
          Math.max(3, x(row.end) - x(row.start)),
          14,
          colors[row.state] || 0x3471a8,
        );
        obj.userData = { row, baseX: obj.position.x, y };
        objects.push(obj);
      }
      base -= group.length * 30 + 12;
    }
    const byId = new Map(objects.map((obj) => [obj.userData.row.id, obj]));
    for (const obj of objects) {
      const before = byId.get(obj.userData.row.after);
      if (!before) continue;
      const edge = new T.BufferGeometry().setFromPoints([
        new T.Vector3(x(before.userData.row.end), before.position.y, 0.1),
        new T.Vector3(x(obj.userData.row.start), obj.position.y, 0.1),
      ]);
      scene.add(new T.Line(edge, new T.LineBasicMaterial({ color: 0x874b16 })));
    }
    if (x(now) >= 0 && x(now) <= width)
      rect(x(now), height / 2, 2, height, 0xb45f26);
    const render = () => renderer.render(scene, camera);
    const movable = objects.filter(
      (o) =>
        writable &&
        o.userData.row.owner === writable &&
        o.userData.row.start > now &&
        ["Booked", "Conflict"].includes(o.userData.row.state),
    );
    drag = new T.DragControls(movable, camera, canvas);
    drag.addEventListener("dragstart", () => {
      dragged = false;
    });
    drag.addEventListener("drag", ({ object }) => {
      object.position.y = object.userData.y;
      dragged = true;
      render();
    });
    drag.addEventListener("dragend", ({ object }) => {
      const { row, baseX } = object.userData,
        delta = ((object.position.x - baseX) / width) * span;
      object.position.x = baseX;
      render();
      if (dragged)
        onMove(
          row,
          Math.round((row.start + delta) / (snap * 1000)) * snap * 1000,
        );
    });
    const ray = new T.Raycaster();
    function hit(event) {
      const b = canvas.getBoundingClientRect();
      ray.setFromCamera(
        {
          x: ((event.clientX - b.left) / b.width) * 2 - 1,
          y: 1 - ((event.clientY - b.top) / b.height) * 2,
        },
        camera,
      );
      return ray.intersectObjects(objects, false)[0]?.object.userData.row;
    }
    canvas.onpointermove = (e) => {
      const r = hit(e);
      canvas.title = r
        ? [
            r.satellite,
            r.procedure,
            r.state,
            new Date(r.start).toISOString(),
          ].join(" · ")
        : "";
    };
    canvas.onclick = (e) => {
      const r = hit(e);
      if (r && !dragged) onSelect(r);
      dragged = false;
    };
    render();
  }
  return { draw };
}
