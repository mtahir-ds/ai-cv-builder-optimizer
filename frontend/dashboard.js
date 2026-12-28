// Draw /api/metrics as tables.
function table(rows) {
  const node = document.createElement("table");
  const columns = Object.keys(Object.values(rows)[0] || {});
  const addRow = (tag, values) => {
    const tr = node.insertRow();
    values.forEach((v) => tr.append(Object.assign(document.createElement(tag), { textContent: v })));
  };
  addRow("th", ["", ...columns]);
  Object.entries(rows).forEach(([name, values]) => addRow("td", [name, ...columns.map((c) => values[c])]));
  return node;
}

fetch("/api/metrics").then((r) => r.json()).then((data) => {
  document.querySelector("#total").append(table({ all: data.total }));
  for (const key of ["by_agent", "by_path"]) document.querySelector(`#${key}`).append(table(data[key]));
});
