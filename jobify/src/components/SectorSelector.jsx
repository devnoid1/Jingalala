import React from "react";
import {
  Layers,
  ShoppingBag,
  Landmark,
  Wrench,
  HardHat,
  ShieldCheck,
  Building2,
  HeartPulse,
  Hotel,
  Laptop,
} from "lucide-react";
import { cn } from "../lib/utils.js";

const SECTOR_ICONS = {
  all: Layers,
  fmcg_quickcommerce: ShoppingBag,
  bfsi_audit: Landmark,
  manufacturing_heavy: Wrench,
  manufacturing_industrial: Wrench,
  construction_testing: HardHat,
  ai_governance: ShieldCheck,
  healthcare_pharma: HeartPulse,
  hospitality: Hotel,
  tech: Laptop,
};

export default function SectorSelector({ sectors = [], selectedSector = "", onSelectSector }) {
  return (
    <div className="w-full overflow-x-auto pb-1 scrollbar-none">
      <div className="flex items-center gap-2 min-w-max">
        {sectors.map((s) => {
          const isSelected = selectedSector === s.code || (!selectedSector && s.code === "all");
          const Icon = SECTOR_ICONS[s.code] || Building2;
          return (
            <button
              key={s.code}
              type="button"
              aria-pressed={isSelected}
              onClick={() => onSelectSector(s.code === "all" ? "" : s.code)}
              className={cn(
                "inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-small font-medium transition-all border",
                isSelected
                  ? "bg-brand text-white border-brand shadow-sm"
                  : "bg-white text-ink-2 border-line hover:border-ink hover:text-ink hover:bg-cream-2"
              )}
            >
              <Icon className={cn("w-4 h-4 shrink-0", isSelected ? "text-white" : "text-muted")} />
              <span>{s.name}</span>
              {s.count > 0 && (
                <span
                  className={cn(
                    "text-caption px-1.5 py-0.5 rounded-full text-[11px] font-semibold leading-none",
                    isSelected ? "bg-white/20 text-white" : "bg-cream-2 text-muted"
                  )}
                >
                  {s.count}
                </span>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
