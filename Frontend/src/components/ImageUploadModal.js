'use client';

import { useState, useRef, useEffect } from 'react';
import { Close } from '@/components/icons';

export default function ImageUploadModal({ isOpen, onClose, onUpload, isLoading }) {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [scale, setScale] = useState(100);
  const [posX, setPosX] = useState(0);
  const [posY, setPosY] = useState(0);
  const [dragActive, setDragActive] = useState(false);
  const [isDraggingImage, setIsDraggingImage] = useState(false);
  const [dragStartPos, setDragStartPos] = useState({ x: 0, y: 0 });
  const fileInputRef = useRef(null);
  const dragRef = useRef(null);
  const imageCircleRef = useRef(null);

  if (!isOpen) return null;

  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'dragenter' || e.type === 'dragover') {
      setDragActive(true);
    } else if (e.type === 'dragleave') {
      setDragActive(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);

    const droppedFiles = e.dataTransfer.files;
    if (droppedFiles && droppedFiles[0]) {
      processFile(droppedFiles[0]);
    }
  };

  const handleInputChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      processFile(e.target.files[0]);
    }
  };

  const processFile = (selectedFile) => {
    if (!selectedFile.type.startsWith('image/')) {
      alert('Please select a valid image file');
      return;
    }

    if (selectedFile.size > 5 * 1024 * 1024) {
      alert('Image size must be less than 5MB');
      return;
    }

    setFile(selectedFile);
    const reader = new FileReader();
    reader.onload = (e) => {
      setPreview(e.target.result);
      setScale(100);
      setPosX(0);
      setPosY(0);
    };
    reader.readAsDataURL(selectedFile);
  };

  const handleImageMouseDown = (e) => {
    if (!preview) return;
    setIsDraggingImage(true);
    setDragStartPos({ x: e.clientX, y: e.clientY });
  };

  const handleMouseMove = (e) => {
    if (!isDraggingImage) return;

    const deltaX = (e.clientX - dragStartPos.x) / 2;
    const deltaY = (e.clientY - dragStartPos.y) / 2;

    setPosX(prev => Math.max(-50, Math.min(50, prev + deltaX)));
    setPosY(prev => Math.max(-50, Math.min(50, prev + deltaY)));

    setDragStartPos({ x: e.clientX, y: e.clientY });
  };

  const handleMouseUp = () => {
    setIsDraggingImage(false);
  };

  const handleUpload = async () => {
    if (!file || !preview || !imageCircleRef.current) return;

    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');
    const size = 192; // 48 * 4 = 192px (w-48 h-48 in tailwind is 192px)

    canvas.width = size;
    canvas.height = size;

    const img = new Image();
    img.onload = async () => {
      ctx.clearRect(0, 0, size, size);
      ctx.save();
      ctx.beginPath();
      ctx.arc(size / 2, size / 2, size / 2, 0, Math.PI * 2);
      ctx.clip();

      const scaledSize = (size * scale) / 100;
      const x = size / 2 - scaledSize / 2 + (posX * size) / 100;
      const y = size / 2 - scaledSize / 2 + (posY * size) / 100;

      ctx.drawImage(img, x, y, scaledSize, scaledSize);
      ctx.restore();

      canvas.toBlob(async (blob) => {
        const adjustedFile = new File([blob], file.name, { type: 'image/png' });
        await onUpload(adjustedFile);
        handleClose();
      }, 'image/png', 0.95);
    };
    img.src = preview;
  };

  const handleClose = () => {
    setFile(null);
    setPreview(null);
    setScale(100);
    setPosX(0);
    setPosY(0);
    if (fileInputRef.current) fileInputRef.current.value = '';
    onClose();
  };

  return (
    <div
      className="fixed inset-0 flex items-center justify-center z-50 p-4"
      onMouseMove={isDraggingImage ? handleMouseMove : undefined}
      onMouseUp={handleMouseUp}
      onMouseLeave={handleMouseUp}
    >
      <div className="fixed inset-0 bg-black/40 backdrop-blur-sm z-40" onClick={handleClose} />

      <div className="bg-white rounded-xl max-w-2xl w-full max-h-[90vh] overflow-y-auto relative z-50 shadow-2xl">
        <button
          type="button"
          onClick={handleClose}
          disabled={isLoading}
          className="absolute top-4 right-4 text-swapcircle-tertiary hover:text-swapcircle-primary transition-colors text-2xl cursor-pointer z-10 disabled:opacity-50"
        >
          <Close className="w-4 h-4" />
        </button>

        <div className="p-8">
          <div className="mb-6">
            <h2 className="heading-primary text-3xl font-bold text-swapcircle-primary mb-2">Upload Profile Photo</h2>
            <p className="text-swapcircle-secondary">Drag your photo here or click to browse</p>
          </div>

          {!preview ? (
            <label
              ref={dragRef}
              onDragEnter={handleDrag}
              onDragLeave={handleDrag}
              onDragOver={handleDrag}
              onDrop={handleDrop}
              className={`border-2 border-dashed rounded-lg p-8 text-center transition-colors block ${
                dragActive ? 'border-swapcircle-primary bg-swapcircle-very-light-blue' : 'border-swapcircle-tertiary hover:border-swapcircle-primary'
              } ${isLoading ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'}`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/jpg,image/png,image/gif,image/webp"
                onChange={handleInputChange}
                disabled={isLoading}
                className="hidden"
              />
              <div className="flex flex-col items-center gap-3 pointer-events-none">
                <svg className="w-12 h-12 text-swapcircle-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
                </svg>
                <div>
                  <p className="text-swapcircle-primary font-semibold">Drag your photo here</p>
                  <p className="text-sm text-swapcircle-secondary">or click to select from computer</p>
                </div>
              </div>
            </label>
          ) : (
            <div className="space-y-6">
              {/* Preview */}
              <div className="flex flex-col items-center gap-4">
                <p className="text-sm text-swapcircle-secondary font-medium">Drag to adjust position</p>
                <div
                  ref={imageCircleRef}
                  className="w-48 h-48 rounded-full bg-swapcircle-very-light-blue flex items-center justify-center overflow-hidden border-2 border-swapcircle-tertiary cursor-move"
                  onMouseDown={handleImageMouseDown}
                >
                  <img
                    src={preview}
                    alt="Preview"
                    className="w-full h-full object-cover select-none"
                    draggable={false}
                    style={{
                      transform: `scale(${scale / 100}) translate(${posX}px, ${posY}px)`,
                      transformOrigin: 'center',
                    }}
                  />
                </div>
                <p className="text-sm text-swapcircle-secondary font-medium">{file.name}</p>
              </div>

              {/* Zoom Control */}
              <div>
                <label className="block text-sm font-medium text-swapcircle-primary mb-2">
                  Zoom: {scale}%
                </label>
                <input
                  type="range"
                  min="50"
                  max="200"
                  value={scale}
                  onChange={(e) => setScale(Number(e.target.value))}
                  disabled={isLoading}
                  className="w-full"
                />
              </div>

              {/* File Info */}
              <div className="bg-swapcircle-very-light-blue p-3 rounded-lg">
                <p className="text-xs text-swapcircle-secondary">
                  Size: {(file.size / 1024).toFixed(1)} KB
                </p>
              </div>
            </div>
          )}

          {/* Action Buttons */}
          <div className="flex gap-3 pt-6 mt-6 border-t border-swapcircle-very-light-blue">
            <button
              type="button"
              onClick={preview ? () => {
                setPreview(null);
                setFile(null);
                if (fileInputRef.current) fileInputRef.current.value = '';
              } : handleClose}
              disabled={isLoading}
              className="flex-1 py-3 px-4 border border-swapcircle-primary rounded-lg text-swapcircle-primary font-semibold hover:bg-swapcircle-very-light-blue transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {preview ? 'Choose Different Photo' : 'Cancel'}
            </button>
            <button
              type="submit"
              onClick={handleUpload}
              disabled={!preview || isLoading}
              className="flex-1 py-3 px-4 btn-primary font-semibold disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isLoading ? 'Uploading...' : 'Upload Photo'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
