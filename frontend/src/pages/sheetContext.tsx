// DEC-061 rework (2026-12-18): the 05_06 print header / order card name facts that the DEC-079 sheet snapshot does not
// copy (brand, customer representative, Rahkaran project code, product type, customer style code, contract number,
// category, product name). They are read LIVE and read-only from their PHASE_02 owners through the existing APIs and
// permissions (order: commercial.order.read, representative masked by the server for viewers; external references:
// identity.external_ref.read; product / style / classes: identity.product.read; brands: identity.customer.read). A
// value that is not recorded shows «ثبت نشده», a value the user may not read «بدون مجوز» - never a guess.
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { g, get, PERM, type ExternalRef } from "../api/phase02";
import { useAuth } from "../auth/context";
import { Representative } from "../components/Phase02";
import { formatJalaliDate } from "../lib/jalali";
import { fetchAllOptions } from "../lib/paging";

const KEY = ["p4", "sheet-context"] as const;
export const NOT_RECORDED = "ثبت نشده";
const NO_ACCESS = "بدون مجوز";
const LOADING = "…";

export interface SheetContext {
  brand: ReactNode;
  representative: ReactNode;
  orderDate: ReactNode;
  rahkaranProject: ReactNode;
  customerStyleCode: ReactNode;
  contractNo: ReactNode;
  productType: ReactNode;
  category: ReactNode;
  productName: ReactNode;
}

/** Live values of one sheet header (serial -> order / style -> product / classes / external references). */
export function useSheetContext(serialId: string | null, orderId: string | null, lineId: string | null): SheetContext {
  const { can } = useAuth();
  const canOrder = can(PERM.orderRead);
  const canProduct = can(PERM.productRead);
  const canRefs = can(PERM.refRead);
  const canCustomer = can(PERM.customerRead);
  const serial = useQuery({
    queryKey: [...KEY, "serial", serialId],
    enabled: !!serialId && can(PERM.serialRead),
    queryFn: async ({ signal }) => (await get(`/identity/serials/${serialId ?? ""}`, g.serial, undefined, signal)).data,
  });
  const order = useQuery({
    queryKey: [...KEY, "order", orderId],
    enabled: !!orderId && canOrder,
    queryFn: async ({ signal }) => (await get(`/commercial/customer-orders/${orderId ?? ""}`, g.order, undefined, signal)).data,
  });
  const brands = useQuery({
    queryKey: [...KEY, "brands", order.data?.customer_id],
    enabled: !!order.data?.brand_id && canCustomer,
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get(`/identity/customers/${order.data?.customer_id ?? ""}/brands`, g.brandPage, p, signal)).data),
  });
  const styleId = serial.data?.style_id ?? null;
  const style = useQuery({
    queryKey: [...KEY, "style", styleId],
    enabled: !!styleId && canProduct,
    queryFn: async ({ signal }) => (await get(`/identity/styles/${styleId ?? ""}`, g.style, undefined, signal)).data,
  });
  const productId = style.data?.product_id ?? null;
  const product = useQuery({
    queryKey: [...KEY, "product", productId],
    enabled: !!productId && canProduct,
    queryFn: async ({ signal }) => (await get(`/identity/products/${productId ?? ""}`, g.product, undefined, signal)).data,
  });
  const classes = useQuery({
    queryKey: [...KEY, "classes"],
    enabled: canProduct && !!(product.data || style.data),
    staleTime: 60_000,
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get("/identity/product-classes", g.classPage, p, signal)).data),
  });
  // external references of every target the sheet belongs to (live ones only, valid_to = null)
  const targets: [string, string | null | undefined][] = [
    ["serial", serialId],
    ["order_line", lineId],
    ["customer_order", orderId],
    ["style", styleId],
    ["product", productId],
  ];
  const refs = useQuery({
    queryKey: [...KEY, "refs", ...targets.map(([, id]) => id ?? "")],
    enabled: canRefs && !!serialId,
    queryFn: async ({ signal }) => {
      const out: ExternalRef[] = [];
      for (const [targetType, targetId] of targets) {
        if (!targetId) continue;
        const d = await fetchAllOptions(async (p) => (await get("/identity/external-refs", g.extRefPage, { target_type: targetType, target_id: targetId, ...p }, signal)).data);
        out.push(...d.items);
      }
      return out;
    },
  });
  const ref = (ns: string): ReactNode => {
    if (!canRefs) return NO_ACCESS;
    if (refs.isError) return "دریافت نشد";
    if (!refs.data) return LOADING;
    const values = [...new Set(refs.data.filter((r) => r.namespace === ns && !r.valid_to).map((r) => r.value))];
    return values.length ? <bdi dir="ltr">{values.join("، ")}</bdi> : NOT_RECORDED;
  };
  const classLabel = (id: string | undefined): ReactNode => {
    if (!canProduct) return NO_ACCESS;
    if (!id || !classes.data) return classes.isError || product.isError || style.isError ? "دریافت نشد" : LOADING;
    return classes.data.items.find((c) => c.product_class_id === id)?.label_fa ?? NOT_RECORDED;
  };
  const o = order.data;
  const fromOrder = (f: () => ReactNode): ReactNode => (!orderId ? NOT_RECORDED : !canOrder ? NO_ACCESS : order.isError ? "دریافت نشد" : !o ? LOADING : f());
  return {
    brand: fromOrder(() => {
      if (!o?.brand_id) return NOT_RECORDED;
      if (!canCustomer) return NO_ACCESS;
      return brands.data?.items.find((b) => b.brand_id === o.brand_id)?.brand_name_fa ?? (brands.isError ? "دریافت نشد" : LOADING);
    }),
    representative: fromOrder(() => (o?.customer_representative_name ? <Representative value={o.customer_representative_name} /> : NOT_RECORDED)),
    orderDate: fromOrder(() => formatJalaliDate(o?.order_date ?? null)),
    rahkaranProject: ref("rahkaran_project_code"),
    customerStyleCode: ref("customer_style_code"),
    contractNo: ref("contract_no"),
    productType: classLabel(product.data?.product_class_id),
    category: classLabel(style.data?.category_id),
    productName: !canProduct ? NO_ACCESS : product.data ? product.data.name_fa : product.isError || style.isError ? "دریافت نشد" : LOADING,
  };
}
