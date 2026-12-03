interface PaginationProps {
  total: number;
  offset: number;
  limit: number;
  itemLabel?: string;
  onPageChange: (nextOffset: number) => void;
}

export function Pagination({
  total,
  offset,
  limit,
  itemLabel = "records",
  onPageChange,
}: PaginationProps) {
  const start = total === 0 ? 0 : offset + 1;
  const end = Math.min(total, offset + limit);
  const currentPage = Math.floor(offset / limit) + 1;
  const totalPages = Math.max(1, Math.ceil(total / limit));

  return (
    <div className="vg-pagination">
      <span>
        Showing {start}–{end} of {total.toLocaleString()} {itemLabel} (Page {currentPage} of{" "}
        {totalPages})
      </span>
      <div style={{ display: "flex", gap: 8 }}>
        <button
          type="button"
          className="vg-btn vg-btn-secondary"
          disabled={offset === 0}
          onClick={() => onPageChange(Math.max(0, offset - limit))}
        >
          Previous
        </button>
        <button
          type="button"
          className="vg-btn vg-btn-secondary"
          disabled={offset + limit >= total}
          onClick={() => onPageChange(offset + limit)}
        >
          Next
        </button>
      </div>
    </div>
  );
}
