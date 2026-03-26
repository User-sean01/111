import * as React from "react"
import { DayPicker } from "react-day-picker"
import "react-day-picker/dist/style.css"
import { motion } from "framer-motion"
import { ChevronLeft, ChevronRight } from "lucide-react"

interface LoginCalendarProps {
  loginDates?: Set<string>
}

export default function LoginCalendar({ loginDates }: LoginCalendarProps) {
  const [month, setMonth] = React.useState(new Date())
  const [pickerOpen, setPickerOpen] = React.useState(false)

  // Switch displayed month to the previous one
  const handlePreviousMonth = () => {
    const newMonth = new Date(month)
    newMonth.setMonth(month.getMonth() - 1)
    setMonth(newMonth)
  }

  // Switch displayed month to the next one
  const handleNextMonth = () => {
    const newMonth = new Date(month)
    newMonth.setMonth(month.getMonth() + 1)
    setMonth(newMonth)
  }

  const months = [
    "January","February","March","April","May","June",
    "July","August","September","October","November","December"
  ]
  const years = Array.from({ length: 11 }, (_, i) => 2020 + i)

  return (
    <motion.div
      initial={{ opacity: 0, y: 15 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      className="rounded-2xl border border-white/50 shadow-md bg-white/70 backdrop-blur-md p-5"
    >
      <h4 className="font-semibold text-slate-700 text-sm mb-3 flex items-center gap-2">
        <span className="w-3 h-3 rounded-md bg-gradient-to-r from-[#3DADFF] to-[#7CCFFF]" />
        Login Calendar
      </h4>

      {/* Custom header navigation (replaces DayPicker’s built-in header) */}
      <div className="flex justify-between items-center mb-3 relative">
        <button
          onClick={handlePreviousMonth}
          className="p-1.5 rounded-full hover:bg-[#3DADFF]/10 transition"
        >
          <ChevronLeft className="w-4 h-4 text-[#3DADFF]" />
        </button>

        <button
          onClick={() => setPickerOpen(!pickerOpen)}
          className="font-semibold text-slate-700 hover:text-[#3DADFF] transition"
        >
          {month.toLocaleString("en-US", { month: "long" })} {month.getFullYear()}
        </button>

        <button
          onClick={handleNextMonth}
          className="p-1.5 rounded-full hover:bg-[#3DADFF]/10 transition"
        >
          <ChevronRight className="w-4 h-4 text-[#3DADFF]" />
        </button>

        {pickerOpen && (
          <div className="absolute z-10 top-8 left-1/2 -translate-x-1/2 bg-white shadow-lg rounded-xl border border-slate-200 p-3 flex gap-2">
            <select
              value={month.getMonth()}
              onChange={(e) => {
                const newMonth = new Date(month)
                newMonth.setMonth(parseInt(e.target.value))
                setMonth(newMonth)
              }}
              className="rounded-lg border border-slate-300 px-2 py-1 text-sm focus:border-[#3DADFF] focus:ring-1 focus:ring-[#3DADFF]"
            >
              {months.map((m, i) => (
                <option key={m} value={i}>{m}</option>
              ))}
            </select>

            <select
              value={month.getFullYear()}
              onChange={(e) => {
                const newMonth = new Date(month)
                newMonth.setFullYear(parseInt(e.target.value))
                setMonth(newMonth)
              }}
              className="rounded-lg border border-slate-300 px-2 py-1 text-sm focus:border-[#3DADFF] focus:ring-1 focus:ring-[#3DADFF]"
            >
              {years.map((y) => (
                <option key={y} value={y}>{y}</option>
              ))}
            </select>
          </div>
        )}
      </div>

      {/* Main calendar – hide the built-in caption and navigation */}
      <DayPicker
        mode="single"
        month={month}
        onMonthChange={setMonth}
        className="rounded-xl"
        components={{
          Caption: () => null, // Hide default caption like “November 2025”
          Nav: () => null,     // Hide default navigation arrows
        } as any}
        styles={{
          caption: { display: "none" }, // Extra safeguard to completely hide the caption
        }}
        modifiers={{
          logged: (day) => loginDates?.has(day.toLocaleDateString("en-CA")) ?? false,
        }}
        modifiersClassNames={{
          logged:
            "relative before:content-[''] before:absolute before:bottom-[6px] before:left-1/2 before:-translate-x-1/2 before:w-1.5 before:h-1.5 before:rounded-full before:bg-gradient-to-r before:from-[#3DADFF] before:to-[#7CCFFF]",
        }}
      />
    </motion.div>
  )
}