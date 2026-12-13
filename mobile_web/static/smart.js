const isLead = () => ["ADMIN", "QUAN_LY"].includes(user?.role);
const esc = escapeHtml;
const states = {
  NEW: "Chờ nhận",
  DOING: "Đang làm",
  REVIEW: "Chờ duyệt",
  DONE: "Đã duyệt",
};
const lines = (items) =>
  items.map((v) => `<div class="line">${esc(v)}</div>`).join("") ||
  "<p>Chưa có dữ liệu</p>";
const bind = (id, fn) => {
  $(id).onclick = async (e) => {
    e.preventDefault();
    try {
      await fn();
    } catch (err) {
      notify(err.message);
    }
  };
};
function clearHub() {
  $("messages").replaceChildren();
  $("past").open = false;
  lastNotice = null;
  for (const id of [
    "panel-home",
    "panel-tasks",
    "answer",
    "draft",
    "exports",
    "ideas",
    "availability",
    "scanResult",
    "historyList",
    "stockList",
    "countList",
    "countDetail",
  ])
    if ($(id)) $(id).replaceChildren();
  $("ask").reset();
  scanned = null;
  $("actionBox").hidden = true;
}
async function picture(input) {
  const file = input.files[0];
  if (!file) return "";
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, 1280 / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = bitmap.width * scale;
  canvas.height = bitmap.height * scale;
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return canvas.toDataURL("image/jpeg", 0.83).split(",")[1];
}
async function renderHub(page) {
  const session = token;
  const [b, d] = await Promise.all([
    api("/api/board"),
    page === "home" ? api("/api/dashboard") : null,
  ]);
  if (!user || session !== token) return;
  const active = b.jobs.filter((t) => t.state !== "DONE");
  const who = (id) => b.team.find((p) => p.id === id)?.name || "—";
  const options = b.team
    .filter((p) => p.active)
    .map(
      (p) =>
        `<option value="${p.id}">NV${String(p.id).padStart(3, "0")} · ${esc(p.name)}</option>`,
    )
    .join("");
  if (page === "home") {
    checkNotices();
    $("panel-home").innerHTML =
      dashboard(b, d, active) +
      `
 <details class="sheet"><summary>Nhập xuất theo năm</summary>${lines(
   Object.entries(b.yearly)
     .reverse()
     .map(
       ([year, r]) =>
         year + " · Nhập " + (r.IN || 0) + " · Xuất " + (r.OUT || 0),
     ),
 )}</details>
 <details class="sheet"><summary>Nhập xuất theo ngày · 30 ngày gần nhất</summary><div class="feed">${lines(
   Object.entries(b.daily)
     .sort()
     .reverse()
     .map(
       ([date, r]) =>
         date + " · Nhập " + (r.IN || 0) + " · Xuất " + (r.OUT || 0),
     ),
 )}</div></details><div class="sheet"><h2>Kế hoạch bổ sung</h2><p>Dựa trên lượng xuất 30 ngày, dự trù 7 ngày và giữ tồn tối thiểu. Hàng chưa có lượt xuất chưa đủ cơ sở dự báo.</p>
 <input id="filterSku" placeholder="Tìm theo mã hoặc tên sản phẩm"><div id="predictions" class="feed"></div></div>
 <details class="sheet"><summary>Tem QR vị trí kho</summary><select id="place">${locations.map((l) => `<option value="${l.id}">${esc(l.label)}</option>`).join("")}</select><button id="label">Tải QR vị trí</button></details>`;
    bind("inventory", () => selectTab("stock"));
    bind("bell", () => $("alarms").scrollIntoView({ behavior: "smooth" }));
    $("quick").oninput = () => {
      $("filterSku").value = $("quick").value;
      $("filterSku").oninput();
    };
    $("quick").onkeydown = (e) => {
      if (e.key === "Enter") $("filterSku").focus();
    };
    bind("work", () => selectTab("tasks"));
    bind("label", () =>
      download(
        "/api/locations/" + $("place").value + "/qr",
        "Vi-tri-" + $("place").value + ".png",
      ),
    );
    $("filterSku").oninput = () => {
      $("predictions").innerHTML = lines(
        b.forecast
          .filter((p) =>
            (p.sku + p.name)
              .toLowerCase()
              .includes($("filterSku").value.toLowerCase()),
          )
          .map(
            (p) =>
              p.sku +
              " · " +
              p.name +
              "　Tồn " +
              p.qty +
              " · " +
              (p.days === null
                ? "Không xuất trong 30 ngày"
                : p.days + " ngày còn lại") +
              " · Nhập thêm " +
              p.buy,
          ),
      );
    };
    $("filterSku").oninput();
  } else if (page === "tasks") {
    $("panel-tasks").innerHTML =
      `<div class="pair"><div class="sheet"><h2>Công việc · ${active.length} đang mở</h2><select id="statusFilter"><option value="">Tất cả trạng thái</option>${Object.entries(
        states,
      )
        .map(([k, v]) => `<option value="${k}">${v}</option>`)
        .join("")}</select>
 ${
   b.jobs
     .map((t) => {
       const next =
         t.state === "REVIEW" && isLead() && t.owner !== user.id
           ? "DONE"
           : t.owner === user.id
             ? { NEW: "DOING", DOING: "REVIEW" }[t.state]
             : null;
       return `<article class="line" data-state="${t.state}"><small>${states[t.state]} · ${t.priority} ${t.overdue ? "· Quá hạn" : ""}</small><h3>${esc(t.title)}</h3>${esc(who(t.owner))} · ${new Date(t.due).toLocaleString("vi-VN")}<p>${esc(t.note)}</p>
 ${t.proof ? `<button data-proof="${t.id}">Xem ảnh</button>` : ""}
 ${next === "REVIEW" ? '<input placeholder="Báo cáo kết quả" maxlength="500"><input type="file" accept="image/*">' : ""}
 ${next ? `<button class="primary" data-next="${next}" data-id="${t.id}">${{ DOING: "Nhận việc", REVIEW: "Gửi duyệt", DONE: "Phê duyệt" }[next]}</button>` : ""}</article>`;
     })
     .join("") || "<p>Bạn chưa có việc được giao.</p>"
 }</div>
 <div><div id="assign"></div><div class="sheet"><h2>Tiến độ</h2>${lines(b.team.map((p) => p.name + " · " + b.jobs.filter((t) => t.owner === p.id && t.state === "DONE").length + "/" + b.jobs.filter((t) => t.owner === p.id).length + " hoàn tất · " + p.receipts30 + " phiếu / 30 ngày"))}</div></div></div>`;
    if (isLead()) {
      assignment("assign", options);
      teamControls(options, b);
    }
    $("statusFilter").onchange = (e) =>
      document
        .querySelectorAll("[data-state]")
        .forEach(
          (a) =>
            (a.hidden = !!e.target.value && a.dataset.state !== e.target.value),
        );
    for (const button of document.querySelectorAll("[data-next],[data-proof]"))
      button.onclick = async () => {
        try {
          if (button.dataset.proof) {
            const img = new Image();
            img.src =
              "data:image/jpeg;base64," +
              (await api("/api/tasks/" + button.dataset.proof + "/proof"))
                .proof;
            button.replaceWith(img);
            return;
          }
          const [note, file] = button.parentNode.querySelectorAll("input");
          if (!confirm("Xác nhận " + button.textContent + "?")) return;
          await api("/api/tasks/" + button.dataset.id, "PATCH", {
            state: button.dataset.next,
            note: note?.value || "",
            proof: file ? await picture(file) : "",
          });
          await renderHub("tasks");
        } catch (e) {
          notify(e.message);
        }
      };
  } else {
    $("availability").textContent = b.gemini
      ? "Hãy kiểm tra số liệu trước khi quyết định."
      : "Chưa cấu hình khóa Gemini. Dự báo và công việc vẫn dùng được ở Tổng quan.";
    $("ask").querySelector("button").disabled = !b.gemini;
    $("ideas").replaceChildren();
    for (const q of [
      "Mặt hàng nào cần nhập thêm?",
      "Tổng hợp công việc của tôi",
      ...(isLead()
        ? [
            "Lập báo cáo vận hành kho",
            "Giao kiểm kê khu B cho NV004 trước 17 giờ ngày mai",
          ]
        : []),
    ]) {
      const btn = document.createElement("button");
      btn.textContent = q;
      btn.onclick = () => {
        $("question").value = q;
      };
      $("ideas").append(btn);
    }
    $("exports").innerHTML = isLead()
      ? '<button id="pdf">Xuất PDF</button><button id="xlsx">Xuất Excel</button>'
      : "";
    if (isLead())
      for (const ext of ["pdf", "xlsx"])
        bind(ext, () =>
          download("/api/summary/" + ext, "KhoQR." + ext, {
            text: $("answer").textContent,
          }),
        );
    $("ask").onsubmit = async (e) => {
      e.preventDefault();
      const btn = $("ask").querySelector("button");
      btn.disabled = true;
      $("answer").textContent = "Đang phân tích…";
      $("draft").replaceChildren();
      try {
        const result = await api("/api/assistant", "POST", {
          question: $("question").value,
          image: await picture($("attachment")),
        });
        if (session !== token) return;
        $("answer").textContent = result.answer;
        if ($("past").open) await loadPast();
        if (result.draft && isLead())
          assignment("draft", options, result.draft);
        if (result.invoice?.length && isLead())
          await invoice(result.invoice, session);
      } catch (e) {
        if (session === token) $("answer").textContent = e.message;
      } finally {
        btn.disabled = false;
      }
    };
  }
}
function assignment(id, options, d = {}) {
  const root = $(id);
  root.innerHTML = `<form class="sheet"><h2>${d.title ? "Kiểm tra đề xuất" : "Giao công việc"}</h2>
 <label>Tên việc<input name="title" required minlength="2" maxlength="180"></label>
 <label>Người nhận<select name="owner" required>${options}</select></label>
 <label>Thời hạn<input name="due" type="datetime-local" required></label>
 <label>Ưu tiên<select name="priority"><option>Thường</option><option>Cao</option></select></label>
 <button class="primary">Xác nhận giao việc</button></form>`;
  const form = root.querySelector("form");
  if (d.title) {
    for (const key of ["title", "owner", "priority"])
      form.elements[key].value = d[key];
    const date = new Date(d.due);
    form.elements.due.value = new Date(+date - date.getTimezoneOffset() * 60000)
      .toISOString()
      .slice(0, 16);
  }
  form.onsubmit = async (e) => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    try {
      await api("/api/tasks", "POST", {
        ...data,
        owner: +data.owner,
        due: new Date(data.due).toISOString(),
      });
      root.replaceChildren();
      notify("Đã giao việc");
      selectTab("tasks");
    } catch (e) {
      notify(e.message);
    }
  };
}
async function download(url, name, data) {
  const res = await fetch(url, {
    method: data ? "POST" : "GET",
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw Error("Không tải được tệp");
  const a = document.createElement("a");
  a.download = name;
  a.href = URL.createObjectURL(await res.blob());
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
async function invoice(rows, session) {
  const products = await api("/api/products?active_only=true");
  if (session !== token) return;
  const form = document.createElement("form");
  form.className = "sheet";
  form.innerHTML =
    '<h2>Phiếu nhập nháp · hàng rời</h2><select name="location">' +
    locations
      .map((l) => `<option value="${l.id}">${esc(l.label)}</option>`)
      .join("") +
    "</select>" +
    rows
      .map(
        (r) =>
          `<div class="line">${esc(r.sku)} · Giá tham khảo ${esc(r.price)}<select required><option value="">Chọn sản phẩm</option>${products.map((p) => `<option value="${p.id}" ${p.sku === r.sku ? "selected" : ""}>${esc(p.sku + " " + p.name)}</option>`).join("")}</select><input type="number" min="1" required value="${esc(r.quantity)}"></div>`,
      )
      .join("") +
    "<button>Xác nhận nhập kho</button>";
  $("draft").append(form);
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!confirm("Ghi phiếu nhập và tăng tồn kho?")) return;
    const items = Array.from(form.querySelectorAll(".line"), (row) => ({
      location_id: +form.elements.location.value,
      product_id: +row.querySelector("select").value,
      quantity: +row.querySelector("input").value,
    }));
    try {
      await api("/api/receipts/IN", "POST", {
        items,
        note: "Đã đối chiếu hóa đơn",
      });
      form.remove();
      notify("Đã nhập hàng");
    } catch (err) {
      notify(err.message);
    }
  };
}

let lastNotice = null;
async function checkNotices() {
  if (!token || !user || document.hidden) return;
  const session = token;
  try {
    const item = await api("/api/notices/latest");
    if (session !== token) return;
    if (lastNotice !== null && item.id > lastNotice) notify(item.message);
    lastNotice = item.id;
  } catch {}
}
setInterval(checkNotices, 30000);
function teamControls(options, b) {
  const section = document.createElement("details");
  section.className = "sheet";
  section.innerHTML =
    '<summary>Quản lý nhóm và gửi thông báo</summary><select id="recipient"><option value="">Tất cả tài khoản đang hoạt động</option>' +
    options +
    '</select><input id="message" maxlength="300" placeholder="Nội dung thông báo"><button id="sendNotice">Gửi thông báo</button><button id="renameStaff">Sửa họ tên nhân viên</button>';
  $("assign").after(section);
  bind("sendNotice", async () => {
    if (
      !confirm(
        "Gửi thông báo tới " +
          $("recipient").selectedOptions[0].textContent +
          "?",
      )
    )
      return;
    const res = await api("/api/notices", "POST", {
      message: $("message").value,
      recipient: +$("recipient").value || null,
    });
    $("message").value = "";
    notify("Đã gửi tới " + res.count + " tài khoản");
  });
  bind("renameStaff", async () => {
    const p = b.team.find((p) => p.id === +$("recipient").value);
    if (!p) return notify("Chọn một nhân viên");
    const name = prompt("Họ tên nhân viên", p.name);
    if (name) {
      await api("/api/team/" + p.id, "PATCH", { full_name: name });
      await renderHub("tasks");
    }
  });
}

async function loadPast() {
  const session = token;
  const history = await api("/api/assistant/history");
  if (session === token)
    $("messages").innerHTML = lines(
      history.map((r) => r.question + " — " + r.answer),
    );
}
$("past").ontoggle = () => {
  if ($("past").open) loadPast().catch((e) => notify(e.message));
};
bind("erase", async () => {
  if (confirm("Xóa toàn bộ lịch sử hỏi đáp của bạn?")) {
    await api("/api/assistant/history", "DELETE");
    $("messages").replaceChildren();
    $("answer").replaceChildren();
    $("draft").replaceChildren();
  }
});
if (token) showApp();
