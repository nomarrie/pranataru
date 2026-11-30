import { useState, useRef, useEffect } from 'react';
import { Send, Bot, User, AlertCircle, MessageCircle, Copy, ThumbsUp, ThumbsDown, RefreshCw, ImagePlus, X } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import logo from '../assets/logo.png';

export default function ChatbotPage() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [feedback, setFeedback] = useState({});
  const [copiedId, setCopiedId] = useState(null);
  const [imagePreview, setImagePreview] = useState(null);
  const fileInputRef = useRef(null);
  const messagesEndRef = useRef(null);

  const suggestedPrompts = [
    "Apa bahaya tingkat polusi udara?",
    "Bagaimana membaca Skor Prioritas Hijau?",
    "Membedakan asap Karhutla vs polusi perkotaan?",
    "Tanaman sekat bakar penahan api Karhutla?",
    "Tanaman yang cocok di tanah kering?"
  ];

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  const handleCopy = (id, text) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const handleImageUpload = (e) => {
    const file = e.target.files[0];
    if (file) {
      const reader = new FileReader();
      reader.onloadend = () => {
        setImagePreview(reader.result);
      };
      reader.readAsDataURL(file);
    }
  };

  const removeImage = () => {
    setImagePreview(null);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const handleSend = async (text, retryImageBase64 = null) => {
    if ((!text.trim() && !imagePreview && !retryImageBase64) || isLoading) return;
    
    let base64Image = retryImageBase64;
    if (!base64Image && imagePreview) {
       base64Image = imagePreview.split(',')[1];
    }
    
    const userMessage = { role: 'user', content: text, image_base64: base64Image };
    const messagesToSend = [...messages.filter(m => !m.error), userMessage];
    setMessages(prev => [...prev, userMessage]);
    setInput('');
    removeImage();
    setIsLoading(true);

    // Fetch IoT sensor data if paired
    let iotContext = '';
    try {
      const rawSession = localStorage.getItem('pranataru_iot_session');
      let token = null;
      if (rawSession) {
        try {
          const parsed = JSON.parse(rawSession);
          token = parsed?.sessionToken || rawSession;
        } catch {
          token = rawSession;
        }
      }
      if (token) {
        const res = await fetch('/api/v1/iot/sensor', {
          headers: { 'X-Session-Token': token }
        });
        const json = await res.json();
        if (json.success && json.data) {
          const d = json.data;
          const metrics = [];
          if (d.pm1_0 != null) metrics.push(`PM1.0=${d.pm1_0}µg/m³`);
          if (d.pm2_5 != null) metrics.push(`PM2.5=${d.pm2_5}µg/m³`);
          if (d.pm10 != null) metrics.push(`PM10=${d.pm10}µg/m³`);
          if (d.temperature_c != null) metrics.push(`Suhu=${d.temperature_c}°C`);
          if (d.humidity_pct != null) metrics.push(`Kelembapan Udara=${d.humidity_pct}%`);
          if (d.soil_moisture_pct != null) metrics.push(`Kelembapan Tanah=${d.soil_moisture_pct}% (${d.soil_status || '-'})`);
          if (d.light_lux != null) metrics.push(`Cahaya=${d.light_lux} lux (${d.light_status || '-'})`);
          if (metrics.length > 0) {
            iotContext = `[Context Data IoT Hardware Lokal Real-Time: ${metrics.join(', ')}, Status: ${d.status || 'Aktif'}. Gunakan data ini untuk menjawab pertanyaan relevan.]\n\n`;
          }
        }
      }
    } catch (e) {
      // ignore if fail
    }

    const payloadMessages = messagesToSend.map(m => {
      // Inject context only to the latest user message
      if (m === userMessage && iotContext) {
         return { role: m.role, content: iotContext + m.content, image_base64: m.image_base64 };
      }
      return { role: m.role, content: m.content, image_base64: m.image_base64 };
    });

    const botMessageId = Date.now();
    setMessages(prev => [...prev, { id: botMessageId, role: 'assistant', content: '' }]);

    try {
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 75000);
      const response = await fetch('/ai-api/v1/chatbot', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: payloadMessages }),
        signal: controller.signal
      });

      if (!response.ok) throw new Error('Gagal terhubung ke AI');
      if (!response.body) throw new Error('Stream AI tidak tersedia');

      const reader = response.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let buffer = '';
      let fullText = '';
      let hasErrored = false;
      let isDone = false;

      const appendContent = (content) => {
        if (!content) return;
        fullText += content;
        setMessages(prev => prev.map(m => m.id === botMessageId ? { ...m, content: fullText } : m));
      };

      const processEvent = (eventText) => {
        const dataLines = eventText
          .split('\n')
          .filter(line => line.startsWith('data: '))
          .map(line => line.slice(6));
        if (!dataLines.length) return;
        const dataStr = dataLines.join('\n').trim();
        if (!dataStr) return;
        if (dataStr === '[DONE]') {
          isDone = true;
          return;
        }
        try {
          const data = JSON.parse(dataStr);
          if (data.error && !data.content) {
            hasErrored = true;
            setMessages(prev => prev.map(m => m.id === botMessageId ? {
              ...m,
              content: fullText || `Maaf, Tara lambat merespons: ${data.error}`,
              error: true
            } : m));
            return;
          }
          appendContent(data.content || '');
        } catch (e) {
          console.error('Tara SSE parse error', e);
        }
      };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        let boundary = buffer.indexOf('\n\n');
        while (boundary !== -1) {
          const eventText = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          processEvent(eventText);
          if (isDone || hasErrored) break;
          boundary = buffer.indexOf('\n\n');
        }
        if (isDone || hasErrored) break;
      }
      buffer += decoder.decode();
      if (buffer.trim() && !isDone && !hasErrored) processEvent(buffer);
      clearTimeout(timeoutId);

      if (!fullText.trim() && !hasErrored) {
        setMessages(prev => prev.map(m => m.id === botMessageId ? {
          ...m,
          content: 'Maaf, Tara belum menerima respons dari model. Coba ulangi dengan pertanyaan yang lebih singkat.',
          error: true
        } : m));
      }
    } catch (error) {
      const message = error.name === 'AbortError'
        ? 'Maaf, Tara terlalu lama merespons. Coba ulangi pertanyaan dengan lebih singkat.'
        : 'Maaf, terjadi kesalahan. Silakan coba lagi.';
      setMessages(prev => prev.map(m => m.id === botMessageId ? { ...m, content: message, error: true } : m));
    } finally {
      setIsLoading(false);
    }
  };

  const renderInputArea = () => (
    <div className="w-full max-w-5xl mx-auto relative">
      {imagePreview && (
        <div className="absolute bottom-full left-6 mb-3 relative inline-block animate-[fadeIn_0.2s_ease-out]">
          <div className="w-24 h-24 rounded-lg overflow-hidden border border-line-strong shadow-lg">
            <img src={imagePreview} alt="Preview" className="w-full h-full object-cover" />
          </div>
          <button 
            onClick={removeImage}
            className="absolute -top-2 -right-2 w-6 h-6 bg-strong hover:bg-danger rounded-full flex items-center justify-center text-white transition-colors border border-line"
          >
            <X size={14} />
          </button>
        </div>
      )}
      <div className="chat-input-bar flex items-center shadow-lg rounded-full w-full bg-panel-alt">
        <input 
          type="file" 
          accept="image/*" 
          className="hidden" 
          ref={fileInputRef} 
          onChange={handleImageUpload}
        />
        <button 
          onClick={() => fileInputRef.current?.click()}
          className="w-12 h-12 flex items-center justify-center text-fg-3 hover:text-fg transition-colors shrink-0 ml-2"
          disabled={isLoading}
        >
          <ImagePlus size={20} />
        </button>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') handleSend(input);
          }}
          placeholder="Ask anything..."
          className="w-full bg-transparent border-none outline-none py-4 pl-2 pr-14 text-sm text-fg placeholder-fg-3 transition-colors"
          disabled={isLoading}
        />
        <button
          onClick={() => handleSend(input)}
          disabled={(!input.trim() && !imagePreview) || isLoading}
          className={`absolute right-2 w-10 h-10 flex items-center justify-center rounded-full transition-all ${
            (input.trim() || imagePreview) && !isLoading 
              ? 'btn-primary-send bg-accent text-[#022c22] cursor-pointer hover:scale-105' 
              : 'bg-transparent text-fg-3 cursor-not-allowed'
          }`}
        >
          <Send size={18} className={(input.trim() || imagePreview) && !isLoading ? 'ml-1' : ''} />
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex flex-col h-full w-full bg-deep text-fg overflow-hidden">


      {/* Chat Area */}
      <div className="flex-1 overflow-y-auto p-4 md:p-8 custom-scrollbar relative">
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center max-w-5xl mx-auto text-center px-4 animate-[fadeIn_0.5s_ease-out] -mt-10">
             <h2 className="text-xl md:text-3xl font-semibold mb-8 text-fg-1">Ada yang bisa <span className="text-accent-fg">Tara</span> bantu hari ini?</h2>
             
             <div className="w-full mb-6 relative">
                {renderInputArea()}
             </div>
             
             <div className="hidden md:flex flex-wrap justify-center gap-3 w-full">
               {suggestedPrompts.map((prompt, idx) => (
                 <button
                   key={idx}
                   onClick={() => handleSend(prompt)}
                   className="chat-prompt-pill px-4 py-2 bg-transparent hover:bg-elevated/50 border border-line-strong rounded-full text-xs text-fg-3 hover:text-fg-1 transition-colors flex items-center gap-2 cursor-pointer"
                 >
                   <span>{prompt}</span>
                 </button>
               ))}
             </div>
          </div>
        ) : (
          <div className="max-w-5xl mx-auto pb-10 pt-16 md:pt-20">
            {messages.map((msg, i) => {
              // Hide <think> block from streaming text
              let displayContent = msg.content;
              if (displayContent.includes('<think>')) {
                if (displayContent.includes('</think>')) {
                  displayContent = displayContent.replace(/<think>[\s\S]*?<\/think>\n*/g, '');
                } else {
                  displayContent = displayContent.replace(/<think>[\s\S]*/g, '');
                }
              }
              displayContent = displayContent.trim();

              return (
              <div key={i} className={`flex gap-4 mb-6 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div className={`max-w-full md:max-w-[85%] px-5 py-3.5 text-[13px] md:text-sm leading-relaxed ${
                  msg.role === 'user' 
                    ? 'bg-accent-bubble border border-[#047857]/30 text-accent-100 rounded-3xl' 
                    : 'bg-transparent text-fg-1'
                }`}>
                  {msg.image_base64 && (
                    <div className="mb-3 rounded-xl overflow-hidden max-w-sm max-h-64 border border-[#047857]/30">
                      <img src={`data:image/jpeg;base64,${msg.image_base64}`} alt="Uploaded" className="w-full h-full object-cover" />
                    </div>
                  )}
                  {displayContent ? (
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm]}
                      components={{
                        h1: ({node, ...props}) => <h1 className="text-xl font-bold mb-2 text-fg" {...props} />,
                        h2: ({node, ...props}) => <h2 className="text-lg font-bold mb-2 mt-4 text-fg" {...props} />,
                        h3: ({node, ...props}) => <h3 className="text-base font-bold mb-1 mt-3 text-fg" {...props} />,
                        p: ({node, ...props}) => <p className="mb-2 last:mb-0" {...props} />,
                        ul: ({node, ...props}) => <ul className="list-disc pl-5 mb-2 space-y-1" {...props} />,
                        ol: ({node, ...props}) => <ol className="list-decimal pl-5 mb-2 space-y-1" {...props} />,
                        li: ({node, ...props}) => <li className="pl-1" {...props} />,
                        table: ({node, ...props}) => <div className="overflow-x-auto my-3 rounded-lg border border-line-strong"><table className="min-w-full text-left text-sm" {...props} /></div>,
                        thead: ({node, ...props}) => <thead className="bg-elevated text-fg-1" {...props} />,
                        tbody: ({node, ...props}) => <tbody className="divide-y divide-line-strong" {...props} />,
                        tr: ({node, ...props}) => <tr className="hover:bg-elevated/30 transition-colors" {...props} />,
                        th: ({node, ...props}) => <th className="px-4 py-2 font-semibold" {...props} />,
                        td: ({node, ...props}) => <td className="px-4 py-2 text-fg-2" {...props} />,
                        strong: ({node, ...props}) => <strong className="font-bold text-fg" {...props} />,
                        a: ({node, ...props}) => <a className="text-accent-fg hover:underline" target="_blank" rel="noopener noreferrer" {...props} />,
                        code: ({node, inline, ...props}) => inline 
                          ? <code className="bg-elevated text-accent-100 px-1.5 py-0.5 rounded text-xs" {...props} />
                          : <pre className="bg-surface-alt p-3 rounded-lg my-2 overflow-x-auto text-xs border border-line"><code {...props} /></pre>
                      }}
                    >
                      {displayContent}
                    </ReactMarkdown>
                  ) : null}
                  {msg.role === 'assistant' && msg.content !== '' && displayContent === '' && (
                     <div className="text-accent-fg animate-pulse text-xs italic opacity-70">
                        Sedang berpikir...
                     </div>
                  )}
                  {msg.role === 'assistant' && msg.content === '' && (
                     <div className="flex items-center h-5">
                       <span className="w-2 h-2 rounded-full bg-accent animate-bounce mx-0.5" style={{animationDelay: '0ms'}}></span>
                       <span className="w-2 h-2 rounded-full bg-accent animate-bounce mx-0.5" style={{animationDelay: '150ms'}}></span>
                       <span className="w-2 h-2 rounded-full bg-accent animate-bounce mx-0.5" style={{animationDelay: '300ms'}}></span>
                     </div>
                  )}
                  {/* Action Icons */}
                  {msg.role === 'assistant' && msg.content !== '' && !displayContent.includes('<think>') && (
                    <div className="flex items-center gap-3 mt-4 text-fg-4">
                      <button 
                        onClick={() => handleCopy(msg.id, displayContent)} 
                        className="hover:text-fg-1 transition-colors p-1 cursor-pointer flex items-center gap-1"
                        title="Salin pesan"
                      >
                        <Copy size={15} />
                        {copiedId === msg.id && <span className="text-[10px] text-accent-fg font-medium animate-[fadeIn_0.2s_ease-out]">Copied!</span>}
                      </button>
                      <button 
                        onClick={() => setFeedback(prev => ({ ...prev, [msg.id]: prev[msg.id] === 'up' ? null : 'up' }))}
                        className={`hover:text-fg-1 transition-colors p-1 cursor-pointer ${feedback[msg.id] === 'up' ? 'text-accent-fg' : ''}`}
                        title="Jawaban baik"
                      >
                        <ThumbsUp size={15} className={feedback[msg.id] === 'up' ? 'fill-current' : ''} />
                      </button>
                      <button 
                        onClick={() => setFeedback(prev => ({ ...prev, [msg.id]: prev[msg.id] === 'down' ? null : 'down' }))}
                        className={`hover:text-fg-1 transition-colors p-1 cursor-pointer ${feedback[msg.id] === 'down' ? 'text-accent-fg' : ''}`}
                        title="Jawaban buruk"
                      >
                        <ThumbsDown size={15} className={feedback[msg.id] === 'down' ? 'fill-current' : ''} />
                      </button>
                      {i === messages.length - 1 && (
                        <button 
                          onClick={() => {
                             const lastUserMsg = [...messages].reverse().find(m => m.role === 'user');
                             if (lastUserMsg) {
                               setMessages(prev => prev.filter(m => m.id !== msg.id && m !== lastUserMsg));
                               handleSend(lastUserMsg.content, lastUserMsg.image_base64 || null);
                             }
                          }}
                          className="hover:text-fg-1 transition-colors p-1 cursor-pointer"
                          title="Tanyakan ulang"
                        >
                          <RefreshCw size={15} />
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </div>
            )})}
            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      {/* Input Area (Only visible if there is chat history) */}
      {messages.length > 0 && (
        <div className="p-4 md:p-6 bg-transparent shrink-0 animate-[slideUp_0.3s_ease-out]">
          {renderInputArea()}
          <div className="text-center mt-3 hidden md:block">
            <span className="text-[10px] text-fg-4 flex items-center justify-center gap-1">
              <AlertCircle size={12} /> AI dapat membuat kesalahan. Harap verifikasi informasi penting.
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
