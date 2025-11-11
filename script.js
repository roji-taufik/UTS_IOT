// Versi baru: ambil data dari endpoint /data_summary.
async function loadData() {
  try {
    const res = await fetch("http://127.0.0.1:5000/data_summary");
    const data = await res.json();

    // Update kartu statistik suhu
    document.getElementById("suhumax").textContent = data.suhumax ?? "-";
    document.getElementById("suhumin").textContent = data.suhumin ?? "-";
    document.getElementById("suhurata").textContent = data.suhurata ?? "-";
    document.getElementById("monthYearMax").textContent =
      data.month_year_max && data.month_year_max.length > 0
        ? data.month_year_max.map((d) => d.month_year).join(", ")
        : "-";

    // Tabel: nilai_suhu_max_humid_max (baris-baris suhu maksimum)
    const tableBody = document.querySelector("#tableData tbody");
    if (!tableBody) return;
    tableBody.innerHTML = "";

    if (Array.isArray(data.nilai_suhu_max_humid_max)) {
      data.nilai_suhu_max_humid_max.forEach((item) => {
        const row = `<tr>
          <td>${item.idx}</td>
          <td>${item.suhu}</td>
          <td>${item.humid}</td>
          <td>${item.kecerahan}</td>
          <td>${item.timestamp}</td>
        </tr>`;
        tableBody.insertAdjacentHTML("beforeend", row);
      });
    } else {
      tableBody.innerHTML = '<tr><td colspan="5">Tidak ada data</td></tr>';
    }
  } catch (err) {
    console.error("Error mengambil data:", err);
  }
}

setInterval(loadData, 5000); // refresh tiap 5 detik
loadData();
