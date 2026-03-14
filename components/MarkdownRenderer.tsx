import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';

// Make sure to import KaTeX's CSS so that the formulas can be displayed correctly

import 'katex/dist/katex.min.css';

interface MarkdownRendererProps {
  children: string;
}

const MarkdownRenderer: React.FC<MarkdownRendererProps> = ({ children }) => {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkMath]}
      rehypePlugins={[rehypeKatex]}
      // Provide some basic styles for the rendered HTML elements to make them more aesthetically pleasing
      components={{
        p: ({ node, ...props }) => <p className="mb-2 last:mb-0" {...props} />,
        ol: ({ node, ...props }) => <ol className="list-decimal list-inside" {...props} />,
        ul: ({ node, ...props }) => <ul className="list-disc list-inside" {...props} />,
        li: ({ node, ...props }) => <li className="mb-1" {...props} />,
      }}
    >
      {children}
    </ReactMarkdown>
  );
};

export default MarkdownRenderer;