// DEC-061 rework (2026-12-18), REV-0805 (2026-12-18): the 05_06 print header / order card name facts that the DEC-079
// sheet snapshot does not copy. The issued sheet is immutable (DEC-079), so every value says where it comes from:
//  - VERSIONED: brand ID and order date are read from the order AT the snapshot's order version
//    (GET /commercial/customer-orders/{id}/versions/{n}, commercial.order.read; the append-only version image).
//    The image has no brand name: the name shown for that ID is its CURRENT name (REV-0813, marked live).
//    The image records only WHETHER a representative was recorded (the name stays in one place, DEC-058).
//  - LIVE («مقدار فعلی»): the representative name (masked by the server for viewers), the external references
//    (Rahkaran project code, customer style code, contract number: identity.external_ref.read) and the product /
//    style / class data (identity.product.read via the serial: identity.serial.read) have no versioned read API; they
//    are current data, NOT part of the serial snapshot or the content hash, and the page marks them as such.
// A value that is not recorded shows «ثبت نشده», a value the user may not read «بدون مجوز», a failed read
// «دریافت نشد» - never a guess and never an endless «…».
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { ApiError } from "../api/client";
import { g, get, PERM, type ExternalRef } from "../api/phase02";
import { useAuth } from "../auth/context";
import { Representative } from "../components/Phase02";
import { formatJalaliDate } from "../lib/jalali";
import { fetchAllOptions } from "../lib/paging";
import { toFaDigits } from "../lib/format";

const KEY = ["p4", "sheet-context"] as const;
export const NOT_RECORDED = "ثبت نشده";
export const NO_ACCESS = "بدون مجوز";
export const NOT_RECEIVED = "دریافت نشد";
export const NOT_FOUND = "یافت نشد";
export const LOADING = "…";
export const LIVE_LABEL = "مقدار فعلی";
export const LIVE_NOTE = "داده جاری، خارج از تصویر سریال و هش محتوا";

export interface SheetContext {
  /** Order version the versioned values were read at (null: the snapshot has no order version). */
  orderVersion: number | null;
  /** Versioned (order at the snapshot's order version). The version image holds the brand ID only (no name):
   * the displayed name is the CURRENT name of that brand (REV-0813), so `brandNameLive` is true whenever `brand` is
   * a resolved name (render it inside <Live>); placeholders («ثبت نشده», «بدون مجوز», ...) are not current data. */
  brand: ReactNode;
  brandNameLive: boolean;
  orderDate: ReactNode;
  /** Live values (render them inside <Live> or in an area labelled as current data). */
  representative: ReactNode;
  rahkaranProject: ReactNode;
  customerStyleCode: ReactNode;
  contractNo: ReactNode;
  productType: ReactNode;
  category: ReactNode;
  productName: ReactNode;
}

function failText(e: unknown): string {
  if (e instanceof ApiError && e.status === 403) return NO_ACCESS;
  if (e instanceof ApiError && e.status === 404) return NOT_FOUND;
  return NOT_RECEIVED;
}

const str = (v: unknown): string | null => (typeof v === "string" && v ? v : null);

/** Values of one sheet header: versioned order facts and live master data (serial -> style -> product / classes,
 * external references). `orderVersion` is the order version of the serial snapshot the sheet was built from. */
export function useSheetContext(serialId: string | null, orderId: string | null, lineId: string | null, orderVersion: number | null): SheetContext {
  const { can } = useAuth();
  const canOrder = can(PERM.orderRead);
  const canProduct = can(PERM.productRead);
  const canRefs = can(PERM.refRead);
  const canCustomer = can(PERM.customerRead);
  const canSerial = can(PERM.serialRead);
  const serial = useQuery({
    queryKey: [...KEY, "serial", serialId],
    enabled: !!serialId && canSerial,
    queryFn: async ({ signal }) => (await get(`/identity/serials/${serialId ?? ""}`, g.serial, undefined, signal)).data,
  });
  // the order as it was at the snapshot (append-only version image)
  const version = useQuery({
    queryKey: [...KEY, "order-version", orderId, orderVersion],
    enabled: !!orderId && orderVersion !== null && canOrder,
    queryFn: async ({ signal }) => (await get(`/commercial/customer-orders/${orderId ?? ""}/versions/${String(orderVersion ?? "")}`, g.version, undefined, signal)).data,
  });
  const image = version.data?.image ?? null;
  const hadRepresentative = image ? image.has_customer_representative === true : null;
  // the live order only for the representative name (not in the version image, DEC-058), and only when one was recorded
  const order = useQuery({
    queryKey: [...KEY, "order", orderId],
    enabled: !!orderId && canOrder && hadRepresentative === true,
    queryFn: async ({ signal }) => (await get(`/commercial/customer-orders/${orderId ?? ""}`, g.order, undefined, signal)).data,
  });
  const customerId = str(image?.customer_id);
  const brandId = str(image?.brand_id);
  const brands = useQuery({
    queryKey: [...KEY, "brands", customerId],
    enabled: !!brandId && !!customerId && canCustomer,
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get(`/identity/customers/${customerId ?? ""}/brands`, g.brandPage, p, signal)).data),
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
    enabled: canProduct && !!(product.data?.product_class_id || style.data?.category_id),
    staleTime: 60_000,
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get("/identity/product-classes", g.classPage, p, signal)).data),
  });
  // the serial resolves the style / product targets: wait for it (data or failure) when it can be read
  const serialSettled = !canSerial || !serialId || serial.isError || !!serial.data;
  const styleSettled = !canProduct || !styleId || style.isError || !!style.data;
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
    enabled: canRefs && !!serialId && serialSettled && styleSettled,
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
  // the style / product targets are unreachable without the serial: an absent value is then «بدون مجوز», not «ثبت نشده»
  const refsPartial = !canSerial || !canProduct;
  const ref = (ns: string): ReactNode => {
    if (!canRefs) return NO_ACCESS;
    if (!serialId) return NOT_RECORDED;
    if (refs.isError) return failText(refs.error);
    if (!refs.data) return LOADING;
    const values = [...new Set(refs.data.filter((r) => r.namespace === ns && !r.valid_to).map((r) => r.value))];
    if (values.length) return <bdi dir="ltr">{values.join("، ")}</bdi>;
    return refsPartial ? NO_ACCESS : NOT_RECORDED;
  };
  // product / style values: serial -> style -> product (-> classes); every missing link ends in an honest state
  const viaSerial = (f: () => ReactNode): ReactNode => {
    if (!canProduct || !canSerial) return NO_ACCESS;
    if (!serialId) return NOT_RECORDED;
    if (serial.isError) return failText(serial.error);
    if (!serial.data) return LOADING;
    if (!styleId) return NOT_RECORDED;
    if (style.isError) return failText(style.error);
    if (!style.data) return LOADING;
    return f();
  };
  const classLabel = (id: string | null | undefined): ReactNode => {
    if (!id) return NOT_RECORDED;
    if (classes.isError) return failText(classes.error);
    if (!classes.data) return LOADING;
    return classes.data.items.find((c) => c.product_class_id === id)?.label_fa ?? NOT_RECORDED;
  };
  const viaProduct = (f: () => ReactNode): ReactNode =>
    viaSerial(() => {
      if (!productId) return NOT_RECORDED;
      if (product.isError) return failText(product.error);
      if (!product.data) return LOADING;
      return f();
    });
  const fromVersion = (f: () => ReactNode): ReactNode => {
    if (!orderId || orderVersion === null) return NOT_RECORDED;
    if (!canOrder) return NO_ACCESS;
    if (version.isError) return failText(version.error);
    if (!image) return LOADING;
    return f();
  };
  // REV-0813: the version image has brand_id only; its name is resolved from the CURRENT brand list (live)
  const brandName = image && brandId && canCustomer && brands.data ? (brands.data.items.find((b) => b.brand_id === brandId)?.brand_name_fa ?? null) : null;
  const brand = fromVersion(() => {
    if (!brandId) return NOT_RECORDED;
    if (!canCustomer) return NO_ACCESS;
    if (brands.isError) return failText(brands.error);
    if (!brands.data) return LOADING;
    return brandName ?? NOT_FOUND;
  });
  return {
    orderVersion,
    brand,
    brandNameLive: brandName !== null && !brands.isError,
    orderDate: fromVersion(() => formatJalaliDate(str(image?.order_date))),
    representative: fromVersion(() => {
      if (!hadRepresentative) return NOT_RECORDED;
      if (order.isError) return failText(order.error);
      if (!order.data) return LOADING;
      return order.data.customer_representative_name ? <Representative value={order.data.customer_representative_name} /> : NOT_RECORDED;
    }),
    rahkaranProject: ref("rahkaran_project_code"),
    customerStyleCode: ref("customer_style_code"),
    contractNo: ref("contract_no"),
    productType: viaProduct(() => classLabel(product.data?.product_class_id)),
    category: viaSerial(() => classLabel(style.data?.category_id)),
    productName: viaProduct(() => product.data?.name_fa ?? NOT_RECORDED),
  };
}

/** «از نسخه N سفارش» caption of the versioned values. */
export function versionCaption(v: number | null): string {
  return v === null ? "سفارش بدون نسخه ثبت‌شده" : `از نسخه ${toFaDigits(v)} سفارش`;
}
