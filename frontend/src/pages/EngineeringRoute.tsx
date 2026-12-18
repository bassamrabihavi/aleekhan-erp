// PHASE_03 routes: /engineering/{dxf,dies,similar,cliches,jigs,skiving,packages}[/id] and /supply/fabrication[/id].
// PHASE_04 routes (04.5): /engineering/bom[/id] (page 15), /engineering/opc[/id] (page 16),
// /engineering/time-studies[/id | /plan/<opc_revision_id>/<opc_operation_id>], /engineering/materials,
// /engineering/production-sheets[/id] (pages 5 / 6).
import { BomPage } from "./BomPage";
import { ClicheDetailPage, ClicheRegistryPage } from "./ClichesPage";
import { MaterialsPage } from "./MaterialsPage";
import { OpcPage } from "./OpcPage";
import { ProductionSheetPage } from "./ProductionSheetPage";
import { TimeStudyPage } from "./TimeStudyPage";
import { DieDetailPage } from "./DieDetailPage";
import { DieRegistryPage, DxfPage } from "./DiesPage";
import { FabricationPage } from "./FabricationPage";
import { JigsPage, PackagesPage, SkivingPage } from "./ToolsPage";
import { segments } from "../lib/router";

export function EngineeringRoute({ route }: { route: string }) {
  if (route.startsWith("/supply")) {
    const [section, id] = segments(route, "/supply");
    if (section === "fabrication") return <FabricationPage key={id ?? "first"} requestId={id ?? null} />;
    return <NotFound />;
  }
  const [section, id, a, b] = segments(route, "/engineering");
  switch (section) {
    case "dxf":
      return <DxfPage />;
    case "dies":
      return id ? <DieDetailPage key={id} dieId={id} /> : <DieRegistryPage />;
    case "similar":
      return <DieRegistryPage similar />;
    case "cliches":
      return id ? <ClicheDetailPage key={id} clicheId={id} /> : <ClicheRegistryPage />;
    case "jigs":
      return <JigsPage />;
    case "skiving":
      return <SkivingPage planId={id ?? null} />;
    case "packages":
      return <PackagesPage packageId={id ?? null} />;
    case "bom":
      return <BomPage key={id ?? "newest"} revisionId={id ?? null} />;
    case "opc":
      return <OpcPage key={id ?? "newest"} revisionId={id ?? null} />;
    case "time-studies":
      return id === "plan" ? <TimeStudyPage key={route} studyId={null} planRevision={a ?? null} planOperation={b ?? null} /> : <TimeStudyPage key={id ?? "list"} studyId={id ?? null} planRevision={null} planOperation={null} />;
    case "materials":
      return <MaterialsPage />;
    case "production-sheets":
      return <ProductionSheetPage key={id ?? "new"} sheetId={id ?? null} />;
    default:
      return <NotFound />;
  }
}

function NotFound() {
  return (
    <div className="page" data-testid="page-not-found">
      <h1>صفحه پیدا نشد</h1>
      <p>
        <a href="#/">بازگشت به پیشخوان</a>
      </p>
    </div>
  );
}
