"use client";
import { useEffect } from "react";
import { cls } from "@/lib/format";

export type ConfirmSpec = {
  title: string;
  body: string;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: "danger" | "normal";
  onConfirm: () => void;
};

/** One reusable yes/no dialog so nothing destructive fires on a single stray tap. */
export default function Confirm({ spec, onClose }: { spec: ConfirmSpec | null; onClose: () => void }) {
  useEffect(() => {
    if (!spec) return;
    const onEsc = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", onEsc);
    return () => document.removeEventListener("keydown", onEsc);
  }, [spec, onClose]);

  if (!spec) return null;
  const danger = spec.tone !== "normal";

  return (
    <div className="fixed inset-0 z-[60] bg-black/70 backdrop-blur-sm grid place-items-center p-4" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirm-title"
        className="w-full max-w-md panel p-5 space-y-3"
        onClick={(e) => e.stopPropagation()}
      >
        <h2 id="confirm-title" className="text-base font-semibold leading-snug">{spec.title}</h2>
        <p className="text-[13px] leading-relaxed text-terminal-text/85">{spec.body}</p>
        <div className="flex gap-2 pt-1">
          <button
            onClick={onClose}
            className="flex-1 py-2.5 rounded border border-terminal-line text-[13px] font-semibold hover:border-terminal-dim"
          >
            {spec.cancelLabel ?? "No, go back"}
          </button>
          <button
            onClick={() => { spec.onConfirm(); onClose(); }}
            className={cls("flex-1 py-2.5 rounded text-[13px] font-bold",
              danger ? "solid-danger hover:brightness-110" : "solid-accent hover:brightness-110")}
          >
            {spec.confirmLabel ?? "Yes, do it"}
          </button>
        </div>
      </div>
    </div>
  );
}
