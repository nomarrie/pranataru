import { useState } from 'react';
import { X, Map, BarChart3, ChevronRight, ChevronLeft, Check, BellRing } from 'lucide-react';
import {
  Sparkles,
  MapPinned,
  Compass,
  Scan,
  Trees,
} from "lucide-react";
import logo from '../assets/logo.png';

const steps = [
  {
    title: "Selamat Datang di PranaTaru",
    desc: "PranaTaru membantu mengidentifikasi area prioritas penghijauan menggunakan Artificial Intelligence (AI), Internet of Things (IoT), dan data geospasial. Ikuti panduan singkat ini untuk mengenal fitur-fitur utamanya.",
    icon: Sparkles,
    color: "bg-primary"
  },
  {
    title: "Eksplorasi Peta & Daftar Lokasi",
    desc: "Jelajahi peta interaktif untuk melihat kondisi lingkungan di berbagai wilayah. Gunakan Daftar Lokasi untuk memilih titik yang telah dipindai dan menampilkan detail analisis pada peta.",
    icon: MapPinned,
    color: "bg-blue-500"
  },
  {
    title: "Smart Compass & Data Geospasial",
    desc: "Gunakan Smart Compass untuk menuju lokasi prioritas penghijauan. Aktifkan layer seperti NDVI, Suhu Permukaan (LST), dan Kualitas Udara agar analisis lingkungan lebih komprehensif.",
    icon: Compass,
    color: "bg-cyan-500"
  },
  {
    title: "Identifikasi Lahan dengan AI",
    desc: "Unggah foto area yang ingin dianalisis. AI akan mengidentifikasi kondisi lingkungan dan memberikan Green Priority Score beserta rekomendasi jenis tanaman yang sesuai.",
    icon: Scan,
    color: "bg-amber-500"
  },
  {
    title: "Mulai Aksi Penghijauan",
    desc: "Gunakan hasil analisis AI sebagai dasar menentukan lokasi dan jenis tanaman yang tepat sehingga kegiatan penghijauan menjadi lebih efektif, terukur, dan berdampak nyata.",
    icon: Trees,
    color: "bg-green-600"
  }
];

export default function TutorialModal({ onClose }) {
  const [currentStep, setCurrentStep] = useState(0);

  const nextStep = () => {
    if (currentStep < steps.length - 1) {
      setCurrentStep(prev => prev + 1);
    } else {
      onClose();
    }
  };

  const prevStep = () => {
    if (currentStep > 0) {
      setCurrentStep(prev => prev - 1);
    }
  };

  const isLast = currentStep === steps.length - 1;
  const isFirst = currentStep === 0;
  const stepData = steps[currentStep];
  const Icon = stepData.icon;

  return (
    <div className="tutorial-modal-backdrop fixed inset-0 z-[10000] flex items-center justify-center p-4 bg-base/40 backdrop-blur-sm animate-[fadeIn_0.3s_ease-out]">
      <div className="tutorial-modal-card w-full max-w-md bg-surface rounded-2xl flex flex-col shadow-(--shadow-modal) border border-glass/5 animate-[slideIn_0.3s_ease-out]">
        
        {/* Header */}
        <div className="flex items-center justify-between p-6 pb-4">
          <div className="flex gap-2">
            {steps.map((_, idx) => (
              <div 
                key={idx} 
                className={`h-1.5 rounded-full transition-all duration-300 ${idx === currentStep ? 'w-8 bg-accent' : 'w-2 bg-elevated'}`}
              />
            ))}
          </div>
          <button 
            onClick={onClose} 
            className="text-fg-4 hover:text-fg transition-colors cursor-pointer text-xs font-bold flex items-center gap-1"
          >
            Skip <X size={14} />
          </button>
        </div>

        {/* Content */}
        <div className="px-6 py-8 flex flex-col items-center text-center h-[240px] justify-center transition-all duration-300">
          {isFirst ? (
            <div className="w-20 h-20 p-2 flex items-center justify-center rounded-full mb-6 shadow-lg bg-white transition-all duration-300 transform scale-100">
              <img src={logo} alt="PranaTaru Logo" className="w-full h-full object-contain" />
            </div>
          ) : (
            <div className={`w-20 h-20 p-3 flex items-center justify-center rounded-full mb-6 shadow-lg ${stepData.color} text-white transition-all duration-300 transform scale-100`}>
              <Icon size={40} />
            </div>
          )}
          <h2 className="text-[21px] md:text-2xl font-bold text-fg mb-3 tracking-tight">{stepData.title}</h2>
          <p className="text-fg-3 text-[13px] md:text-sm leading-relaxed max-w-sm">
            {stepData.desc}
          </p>
        </div>

        {/* Footer */}
        <div className="p-6 mt-auto flex gap-3">
          {!isFirst && (
            <button
              onClick={prevStep}
              aria-label="Kembali ke langkah tutorial sebelumnya"
              className="btn-secondary-action px-4 py-3 bg-elevated hover:bg-strong text-fg rounded-xl font-bold transition-colors cursor-pointer shadow-sm"
            >
              <ChevronLeft size={20} />
            </button>
          )}
          <button
            onClick={nextStep}
            className="btn-primary-action flex-1 flex items-center justify-center gap-2 py-3 bg-accent hover:bg-[#059669] text-[#0B1121] rounded-xl font-bold text-[15px] transition-colors cursor-pointer shadow-sm"
          >
            {isLast ? (
              <>Finish <Check size={18} /></>
            ) : (
              <>Next <ChevronRight size={18} /></>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
