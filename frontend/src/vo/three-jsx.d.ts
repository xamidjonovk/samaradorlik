// React 19 removed the global `JSX` namespace (it now lives at `React.JSX`).
// The verbatim-ported 3D office scene (OfficeCanvas3D.tsx) was written against
// React 18 and references the global `JSX.Element` plus three.js intrinsic
// elements (<mesh>, <group>, <boxGeometry>, …) provided by @react-three/fiber.
// Recreate a global JSX namespace that mirrors React.JSX and adds R3F's
// ThreeElements so the copied scene type-checks under React 19 + R3F v9.
import type * as React from "react";
import type { ThreeElements } from "@react-three/fiber";

declare global {
  namespace JSX {
    type Element = React.JSX.Element;
    type ElementClass = React.JSX.ElementClass;
    type ElementAttributesProperty = React.JSX.ElementAttributesProperty;
    type ElementChildrenAttribute = React.JSX.ElementChildrenAttribute;
    type LibraryManagedAttributes<C, P> = React.JSX.LibraryManagedAttributes<C, P>;
    interface IntrinsicAttributes extends React.JSX.IntrinsicAttributes {}
    interface IntrinsicClassAttributes<T> extends React.JSX.IntrinsicClassAttributes<T> {}
    interface IntrinsicElements extends React.JSX.IntrinsicElements, ThreeElements {}
  }
}
