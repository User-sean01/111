// This file is now a "global script" because it has no top-level imports or exports.

declare global {
  namespace JSX {
    interface IntrinsicElements {
      // By removing the import, we use a simpler but effective type definition.
      // This solves the JSX compilation error.
      'math-field': React.DetailedHTMLProps<React.HTMLAttributes<any>, any>;
    }
  }
}