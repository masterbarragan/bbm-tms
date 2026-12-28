import type { ReactNode } from "react";
import { useTitle } from "../lib/useTitle";

export function Page(props: { title: string; actions?: ReactNode; children: ReactNode }) {
  useTitle(props.title);
  return (
    <>
      <header className="page-header">
        <h1>{props.title}</h1>
        {props.actions}
      </header>
      {props.children}
    </>
  );
}
