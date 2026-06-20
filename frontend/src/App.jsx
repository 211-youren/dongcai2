import React, { useState } from "react";
import Sidebar from "./components/Sidebar";
import SystemOverview from "./pages/SystemOverview";
import StockDiagnosis from "./pages/StockDiagnosis";
import BacktestSandbox from "./pages/BacktestSandbox";
import PaperTrading from "./pages/PaperTrading";
import PricingDashboard from "./pages/PricingDashboard";

function App() {
  const [currentPage, setCurrentPage] = useState("Overview");

  // Dynamically render active quant cabin
  function renderActivePage() {
    switch (currentPage) {
      case "Overview":
        return <SystemOverview />;
      case "Diagnosis":
        return <StockDiagnosis />;
      case "Backtest":
        return <BacktestSandbox />;
      case "PaperTrading":
        return <PaperTrading />;
      case "Pricing":
        return <PricingDashboard />;
      default:
        return <SystemOverview />;
    }
  }

  return (
    <div className="flex w-screen min-h-screen bg-background overflow-hidden font-sans text-slate-200">
      {/* Premium Vertical Sidebar Navigation */}
      <Sidebar currentPage={currentPage} setCurrentPage={setCurrentPage} />

      {/* Main Quantitative Work Space */}
      <div className="flex-1 flex flex-col bg-transparent overflow-hidden px-8 py-6">
        {renderActivePage()}
      </div>
    </div>
  );
}

export default App;
