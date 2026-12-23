import { motion } from 'framer-motion'
import { ArrowUpRight, Command } from 'lucide-react'

export function PagePlaceholder({ title, index }: { title: string; index: number }) {
  return <motion.section initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .28 }} className="page-wrap">
    <div className="eyebrow"><span className="eyebrow-dot"/>SYSTEMS / 0{index + 1}</div>
    <div className="page-heading"><div><h1>{title}</h1><p>Supply chain risk intelligence and resilience workspace.</p></div><button className="button button-quiet"><Command size={14}/> Workspace <ArrowUpRight size={14}/></button></div>
    <div className="foundation-card"><div className="card-mark">SG<span>•</span></div><div><div className="card-title">Intelligence workspace ready</div><p>Connect to the SUPPLYGUARD API to begin exploring operational intelligence.</p></div><div className="card-foot"><span className="status-dot"/> FOUNDATION MODE</div></div>
  </motion.section>
}
