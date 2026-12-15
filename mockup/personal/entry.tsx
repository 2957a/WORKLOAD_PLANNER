import React from 'react'
import {createRoot} from 'react-dom/client'
import GithubGraph from './components/ui/github-graph'
let root
window.mountLoad=(node,data,name,size)=>{
 root?.unmount()
 root=node?createRoot(node):null
 root?.render(<GithubGraph account={name} data={data} months={12} variant="ocean" cellSize={size} cellGap={3} cellRadius={4} animation="wave" animationSpeed={4} ambientEffect="none" autoFit={false} showAccount={false} showLegend={false}/>)
}
