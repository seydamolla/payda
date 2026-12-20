import type { HTMLAttributes } from "react";
declare module "react" {
  namespace JSX {
    interface IntrinsicElements {
      "campus-picture": HTMLAttributes<HTMLElement> & {scene: string};
    }
  }
}
