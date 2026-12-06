import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DataTable, Pager } from "@/components/DataTable";

describe("DataTable", () => {
  it("renders rows and fires row clicks", () => {
    const onClick = vi.fn();
    render(<DataTable rows={[{ id: "1", name: "Bianglala" }]} onRowClick={onClick}
      columns={[{ key: "n", header: "Nama", primary: true, render: (r) => r.name }]} />);
    const cells = screen.getAllByText("Bianglala");
    expect(cells.length).toBeGreaterThan(0);
    fireEvent.click(cells[0]);
    expect(onClick).toHaveBeenCalledWith({ id: "1", name: "Bianglala" });
  });
  it("shows the empty state", () => {
    render(<DataTable rows={[]} columns={[{ key: "n", header: "Nama", render: () => null }]} />);
    expect(screen.getAllByText(/Belum ada data/).length).toBeGreaterThan(0);
  });
  it("pages forward", () => {
    const onChange = vi.fn();
    render(<Pager page={1} size={25} total={60} onChange={onChange} />);
    fireEvent.click(screen.getByLabelText(/berikutnya/i));
    expect(onChange).toHaveBeenCalledWith(2);
  });
});
