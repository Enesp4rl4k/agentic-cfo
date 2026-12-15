"use client";

import { useParams } from "next/navigation";
import { CustomerCardView } from "@/components/musteri/CustomerCardView";

/** Müşteri kartı. The key is a customer key from the list, or any open item id of the customer (the links on /bu-hafta). */
export default function CustomerCardPage() {
  const params = useParams<{ key: string }>();
  const key = Array.isArray(params.key) ? params.key[0] : params.key;
  return <CustomerCardView routeKey={decodeURIComponent(key ?? "")} />;
}
