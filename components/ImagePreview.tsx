import React, { useState } from 'react';

interface ImagePreviewProps {
  image: {
    data: string;
    mimeType: string;
    fileName?: string;
  };
  onRemove?: () => void;
  readonly?: boolean;
  className?: string;
  imgClassName?: string; // allow caller to control inner <img> sizing
}

// Custom icon components
const XMarkIcon: React.FC<{ className?: string }> = ({ className = "w-4 h-4" }) => (
  <svg className={className} fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12" />
  </svg>
);

const MagnifyingGlassIcon: React.FC<{ className?: string }> = ({ className = "w-4 h-4" }) => (
  <svg className={className} fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
  </svg>
);

export const ImagePreview: React.FC<ImagePreviewProps> = ({ 
  image, 
  onRemove, 
  readonly = false,
  className = "",
  imgClassName = ""
}) => {
  const [showModal, setShowModal] = useState(false);
  
  const imageUrl = `data:${image.mimeType};base64,${image.data}`;
  
  // Check whether the file is an image
  const isImage = image.mimeType.startsWith('image/');
  
  if (!isImage) {
    // For non-image files (e.g. PDF), show a generic file card instead
    return (
      <div className={`relative inline-block ${className}`}>
        <div className="w-20 h-20 bg-gray-100 border-2 border-dashed border-gray-300 rounded-lg flex flex-col items-center justify-center text-xs text-gray-500">
          <div className="text-lg">📄</div>
          <div className="truncate w-full text-center px-1">
            {image.fileName || 'PDF'}
          </div>
        </div>
        {!readonly && onRemove && (
          <button
            onClick={onRemove}
            className="absolute -top-2 -right-2 bg-red-500 text-white rounded-full p-1 hover:bg-red-600 transition-colors"
          >
            <XMarkIcon className="w-3 h-3" />
          </button>
        )}
      </div>
    );
  }

  return (
    <>
      <div className={`relative inline-block group ${className}`}>
        <img
          src={imageUrl}
          alt={image.fileName || "Uploaded image"}
          className={`max-w-full max-h-40 w-auto h-auto object-contain rounded-lg border border-gray-200 shadow-sm cursor-pointer hover:shadow-md transition-shadow ${imgClassName}`}
          onClick={() => setShowModal(true)}
        />
        
        {/* Show magnifying glass overlay on hover */}
        <div
          className="absolute inset-0 bg-black bg-opacity-0 group-hover:bg-opacity-20 rounded-lg flex items-center justify-center opacity-0 group-hover:opacity-100 transition-all cursor-pointer"
          onClick={() => setShowModal(true)}
        >
          <MagnifyingGlassIcon className="w-6 h-6 text-white" />
        </div>
        
        {!readonly && onRemove && (
          <button
            onClick={onRemove}
            className="absolute -top-2 -right-2 bg-red-500 text-white rounded-full p-1 opacity-0 group-hover:opacity-100 transition-opacity hover:bg-red-600"
          >
            <XMarkIcon className="w-3 h-3" />
          </button>
        )}
      </div>

      {/* Full-screen image preview modal */}
      {showModal && (
        <div 
          className="fixed inset-0 bg-black bg-opacity-75 flex items-center justify-center z-50 p-4"
          onClick={() => setShowModal(false)}
        >
          <div className="relative max-w-4xl max-h-4xl">
            <img
              src={imageUrl}
              alt={image.fileName || "Uploaded image"}
              className="max-w-full max-h-full object-contain rounded-lg"
              onClick={(e) => e.stopPropagation()}
            />
            <button
              onClick={() => setShowModal(false)}
              className="absolute top-4 right-4 bg-black bg-opacity-50 text-white rounded-full p-2 hover:bg-opacity-75 transition-colors"
            >
              <XMarkIcon className="w-6 h-6" />
            </button>
            {image.fileName && (
              <div className="absolute bottom-4 left-4 bg-black bg-opacity-50 text-white px-3 py-1 rounded-full text-sm">
                {image.fileName}
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
};

export default ImagePreview;