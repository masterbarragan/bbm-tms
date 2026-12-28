import type { ReactNode } from "react";
import { Empty } from "./states";
import { useTitle } from "../lib/useTitle";

export function NotFound({ title, children }: { title: string; children?: ReactNode }) {
  useTitle(title);
  return <Empty title={title}>{children}</Empty>;
}
