const paths = {
  home: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  scan: "M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5m0-4h18 M8 8h2m4 8h2",
  stock: "M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5M12 12v10M7.5 4.5l9 5",
  count: "M8 5H5v16h14V5h-3M8 3h8v4H8z M8 14l3 3 5-6",
  history: "M3 11a9 9 0 1 1 2 7M3 5v6h6 M12 7v6l3 2",
  tasks: "M4 12l5 5L20 6",
  ai: "M10 3Q10 11 2 12Q10 13 10 21Q11 13 18 12Q11 11 10 3z M19 2v6m-3-3h6",
  bell: "M4 17h16l-2-4V9a6 6 0 0 0-12 0v4z M10 21h4",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0ZM15 15l6 6",
  group:
    "M15 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM3 21v-2a6 5 0 0 1 6-5h4a6 5 0 0 1 6 5v2 M19 5q5 3 0 6M20 15q3 1 3 5",
  layers: "M2 8l10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5",
};
function icon(key) {
  return `<svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[key]}"/></svg>`;
}
const rail = document.createElement("aside");
rail.className = "rail";
for (const btn of document.querySelectorAll(".tabs [data-tab]")) {
  const key = btn.dataset.tab;
  const title = btn.textContent.slice(1).trim();
  btn.querySelector("span").innerHTML = icon(key);
  const link = document.createElement("button");
  link.innerHTML = icon(key);
  link.title = title;
  link.onclick = () => btn.click();
  rail.append(link);
}
$("appSection").prepend(rail);
function pageTitle(name) {
  const btn = document.querySelector('.tabs [data-tab="' + name + '"]');
  document.querySelector(".top-intro h1").textContent =
    name === "home" ? "Tổng quan kho" : btn.textContent.trim();
  document.querySelector(".top-intro p").textContent =
    "KhoQR Smart  ·  " + user.full_name;
  const role = document.createElement("small");
  role.textContent = user.role.replaceAll("_", " ");
  $("profile").textContent = user.full_name;
  $("profile").append(role);
  document.querySelector(".avatar").textContent = user.full_name
    .trim()
    .split(/\s+/)
    .slice(-2)
    .map((s) => s[0])
    .join("")
    .toUpperCase();
  Array.from(rail.children).forEach((item, i) =>
    item.classList.toggle(
      "current",
      document.querySelectorAll(".tabs [data-tab]")[i] === btn,
    ),
  );
  window.scrollTo(0, 0);
}
function metric(symbol, value, label, detail, color) {
  return `<div class="metric" style="--accent:${color}"><div><i>${icon(symbol)}</i><small>${detail}</small></div><b>${value.toLocaleString("vi-VN")}</b>${label}</div>`;
}
function trend(daily) {
  const days = Array.from({ length: 14 }, (_, i) => {
    const date = new Date(Date.now() + 7 * 3600000 - (13 - i) * 86400000)
      .toISOString()
      .slice(0, 10);
    return { date, ...daily[date] };
  });
  const peak = Math.max(1, ...days.flatMap((x) => [x.IN || 0, x.OUT || 0]));
  const x = (i) => 35 + i * 25;
  const y = (n) => 153 - (132 * n) / peak;
  const grid = [0, 0.25, 0.5, 0.75, 1]
    .map(
      (t) =>
        `<path d="M35 ${y(t * peak)}h325" stroke="#877760" stroke-dasharray="4 5"/><text x="28" y="${4 + y(t * peak)}" text-anchor="end">${Math.round(t * peak)}</text>`,
    )
    .join("");
  const series = ["IN", "OUT"]
    .map((key, k) => {
      const points = days.map((d, i) => [x(i), y(d[key] || 0)]);
      return `<g stroke="${k ? "#ff8f1f" : "#65bef4"}" stroke-width="2"><polyline stroke-dasharray="${k ? "none" : "5 4"}" fill="none" points="${points.join(" ")}"/>${points.map(([a, b], i) => `<circle cx="${a}" cy="${b}" r="${k ? 3 : 2}" fill="#30251a"><title>${days[i].date} · ${key} · ${days[i][key] || 0}</title></circle>`).join("")}</g>`;
    })
    .join("");
  return `<svg class="trend" viewBox="0 0 380 180" role="img" aria-label="Lượng nhập và xuất trong 14 ngày">${grid + series}${days.map((d, i) => (i % 3 ? "" : `<text x="${x(i)}" y="174" text-anchor="middle">${d.date.slice(5).split("-").reverse().join("/")}</text>`)).join("")}</svg>`;
}
function ring(jobs) {
  let offset = 0;
  const colors = ["#e78319", "#64b4e5", "#a861bb", "#26b7a0"];
  const segments = [],
    labels = [];
  Object.entries(states).forEach(([k, label], i) => {
    const count = jobs.filter((t) => t.state === k).length;
    const end = offset + (100 * count) / (jobs.length || 1);
    if (count) segments.push(`${colors[i]} ${offset}% ${end}%`);
    offset = end;
    labels.push(
      `<div class="legend"><i style="background:${colors[i]}"></i>${label}<b>${count}</b></div>`,
    );
  });
  return `<div class="donut" style="background:conic-gradient(${segments.join(",") || "#504538 0% 100%"})"><strong>${jobs.length}</strong></div>${labels.join("")}`;
}
function dashboard(b, d, active) {
  const buy = b.forecast.filter((p) => p.buy).length;
  const peak = Math.max(1, ...d.chart.map((m) => m.xuat));
  return `<div class="tools">
 <button id="inventory">${icon("stock")} ${d.stock_total.toLocaleString("vi-VN")} tồn kho</button>
 <span>${icon("group")} ${b.team.length} tài khoản ${b.demo ? "<em>Demo</em>" : ""}</span>
 <label>${icon("search")}<input type="search" id="quick" aria-label="Tìm sản phẩm" placeholder="Tìm sản phẩm…"></label>
 <button id="bell" aria-label="Cảnh báo">${icon("bell")}<sup>${b.alerts.length}</sup></button></div>
 <div class="metrics">
 ${metric("tasks", active.length, "Công việc đang mở", active.filter((t) => t.overdue).length + " quá hạn", "#ff931a")}
 ${metric("stock", d.product_count, "Loại sản phẩm", d.package_count + " kiện hàng", "#5abaf7")}
 ${metric("layers", buy, "Sản phẩm cần bổ sung", "Dự trù 7 ngày", "#1bd4ac")}
 ${metric("group", b.team.filter((p) => p.active).length, "Tài khoản hoạt động", b.jobs.filter((t) => t.state === "DONE").length + " việc đã duyệt", "#ff931a")}
 </div>
 <div class="pair charts">
 <div class="sheet"><h2>Xuất kho theo tháng</h2><p>Số dòng giao dịch xuất trong 6 tháng</p>
 <div class="plot">${d.chart.map((m) => `<div class="month"><i style="height:${(m.xuat / peak) * 90}%;background:${m.xuat === peak ? "#e77d10" : "#ffe0af"}" title="${m.xuat}"><b>${m.xuat}</b></i><span>${m.month.slice(5)}/${m.month.slice(2, 4)}</span></div>`).join("")}</div></div>
 <div class="sheet"><h2>Xu hướng nhập xuất</h2><p><strong style="color:#65bef4">● Nhập</strong>　<strong style="color:#ff9e40">● Xuất</strong>　· 14 ngày qua</p>${trend(b.daily)}</div>
 <div class="sheet"><h2>Tiến độ công việc</h2>${ring(b.jobs)}</div>
 <div class="sheet"><h2>Giao dịch gần đây</h2>${lines(d.recent.map((r) => r.sku + "　·　" + r.action + "　" + r.delta))}</div>
 <div class="sheet" id="alarms"><h2>Cần xử lý · ${b.alerts.length}</h2><div class="feed">${lines(b.alerts)}</div><button id="work">Mở công việc →</button></div>
 <div class="sheet"><h2>Thông báo</h2><div class="feed">${lines(b.notices)}</div></div></div>
 <div class="sheet">Tháng này　·　Nhập ${d.incoming_month}　·　Xuất ${d.outgoing_month} ${b.value === null ? "" : "　·　Trị giá tồn " + b.value.toLocaleString("vi-VN") + " ₫"}</div>`;
}
