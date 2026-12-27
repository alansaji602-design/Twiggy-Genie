import { useCallback, useEffect, useRef, useState } from 'react'

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition

/** Speech in and out with the browser's own engine. `supported` is false where it is missing. */
export function useVoice({ onText }) {
  const [listening, setListening] = useState(false)
  const [heard, setHeard] = useState('')
  const [speaking, setSpeaking] = useState(false) // read replies aloud
  const [problem, setProblem] = useState('')
  const recogniser = useRef(null)
  const callback = useRef(onText)
  useEffect(() => {
    callback.current = onText
  })
  useEffect(() => () => {
    recogniser.current?.abort()
    window.speechSynthesis?.cancel()
  }, [])

  const listen = useCallback((language) => {
    if (recogniser.current) {
      recogniser.current.stop()
      return
    }
    window.speechSynthesis?.cancel()
    setProblem('')
    setHeard('')
    const r = new Recognition()
    r.lang = language
    r.interimResults = true
    r.onresult = (event) => {
      const text = [...event.results].map((x) => x[0].transcript).join(' ')
      setHeard(text)
      if (event.results[event.results.length - 1].isFinal) {
        setSpeaking(true) // someone who speaks probably wants to hear the answer
        callback.current(text)
      }
    }
    r.onerror = (event) => {
      if (event.error === 'not-allowed') {
        setProblem('Allow microphone access in your browser to talk to Genie.')
      } else if (event.error !== 'aborted') setProblem('I did not catch that. Please try again.')
    }
    r.onend = () => {
      recogniser.current = null
      setListening(false)
      setHeard('')
    }
    recogniser.current = r
    r.start()
    setListening(true)
  }, [])

  const say = useCallback((text) => {
    if (!speaking || !window.speechSynthesis) return
    window.speechSynthesis.cancel()
    const words = new SpeechSynthesisUtterance(text.replaceAll('₹', 'rupees ').replaceAll('×', ''))
    words.lang = 'en-IN'
    window.speechSynthesis.speak(words)
  }, [speaking])

  const toggleSpeaking = useCallback(() => {
    if (speaking) window.speechSynthesis?.cancel()
    setSpeaking(!speaking)
  }, [speaking])

  return { supported: Boolean(Recognition), listening, heard, speaking, problem, listen, say,
    toggleSpeaking }
}
