// PHASE_03 routes: /engineering/{dxf,dies,similar,cliches,jigs,skiving,packages}[/id] and /supply/fabrication[/id].
import { ClicheDetailPage, ClicheRegistryPage } from "./ClichesPage";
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
  const [section, id] = segments(route, "/engineering");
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
