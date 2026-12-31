import type { Feature, NavItem } from "./feature";

const modules = import.meta.glob<Feature>("../features/*/feature.tsx", {
  eager: true,
  import: "default",
});
const features = Object.values(modules);
const byOrder = (a: NavItem, b: NavItem) => a.order - b.order;

export const projectRoutes = features.flatMap((feature) => feature.projectRoutes ?? []);
export const globalRoutes = features.flatMap((feature) => feature.globalRoutes ?? []);
export const publicRoutes = features.flatMap((feature) => feature.publicRoutes ?? []);
export const projectNav = features.flatMap((feature) => feature.projectNav ?? []).sort(byOrder);
export const projectBar = features.flatMap((feature) => feature.projectBar ?? []);
export const globalNav = features.flatMap((feature) => feature.globalNav ?? []).sort(byOrder);
