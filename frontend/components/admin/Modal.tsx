/**Small modal for admin pages (Phase 15 Step 2).

Fixed overlay with a centred card; the ✕ button and the
backdrop close it. Content scrolls on small screens.
*/

"use client";

import type { ReactNode } from "react";

export function Modal({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center md:items-center">
      <button
        aria-label="Close"
        onClick={onClose}
        className="absolute inset-0 bg-black/50"
      />
      <div className="relative max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-t-xl bg-white p-4 shadow-lg md:rounded-xl md:p-6">
        <div className="mb-4 flex items-start justify-between gap-3">
          <h2 className="text-lg font-bold">{title}</h2>
          <button
            aria-label="Close"
            onClick={onClose}
            className="rounded-lg border border-line px-3 py-1.5 text-sm font-medium"
          >
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
