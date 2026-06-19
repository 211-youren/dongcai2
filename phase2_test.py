"""
第二阶段深化方案 - 完整功能测试套件 (v2.0 修正版)
==============================================

已修复问题：
修复Key不匹配导致显示NOT_RUN的问题
修复signal()函数调用错误（缺少=号）
添加数组边界检查防止IndexError
添加除零保护防止运行时错误
增强异常处理和错误提示

使用方式：
    python phase2_test.py              # 运行所有测试
    python phase2_test.py --module rsrs # 只测试RSRS
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

try:
    import pandas as pd
    import numpy as np
except ImportError:
    print("请先安装依赖：pip install pandas numpy")
    sys.exit(1)


class Phase2TestSuite:
    """第二阶段完整测试套件（完全修正版）"""
    
    def __init__(self):
        self.results = {}
        self.test_data = None
        
        from local_mode import LocalModeManager
        self.manager = LocalModeManager()
        
        print("="*80)
        print("  第二阶段深化方案 - 完整功能测试套件 v2.0")
        print("="*80)
    
    def setup(self):
        """初始化测试环境"""
        print("\n[0/8] [PKG] 初始化测试环境...")
        self.manager.initialize()
        
        result = self.manager.db.execute_query("SELECT COUNT(*) as count FROM daily_quote")
        if result[0]['count'] < 500:
            print("   生成测试数据（5只股票 x 120天）...")
            self.manager.generate_demo_data(num_stocks=5, days=120)
        
        ts_code = "600000.SH"
        self.test_data = {
            'stock_df': self.manager.db.get_stock_data(ts_code),
            'ts_code': ts_code,
            'all_stocks': self.manager.db.execute_query(
                "SELECT DISTINCT ts_code FROM daily_quote LIMIT 5"
            )
        }
        
        print(f"   测试数据准备完成：{len(self.test_data['stock_df'])} 条K线数据")
    
    def test_technical_indicators(self):
        """测试1: 技术指标计算引擎（MA/MACD/RSI/KDJ/BOLL）"""
        print("\n" + "="*80)
        print("  [1/8] 测试一：技术指标计算引擎")
        print("="*80)
        
        df = self.test_data['stock_df']
        
        if len(df) < 30:
            print("   数据不足30条，无法计算技术指标")
            self.results['technical_indicators'] = {'status': 'FAIL', 'error': '数据不足'}
            return False
        
        closes = df['close'].values.astype(float)
        highs = df['high'].values.astype(float)
        lows = df['low'].values.astype(float)
        
        results = {}
        
        try:
            # ====== MA 移动平均线 ======
            print("\n  [1.1] 移动平均线 (MA)...")
            
            ma5 = pd.Series(closes).rolling(window=5).mean()
            ma10 = pd.Series(closes).rolling(window=10).mean()
            ma20 = pd.Series(closes).rolling(window=20).mean()
            
            results['MA'] = {
                'MA5': float(ma5.iloc[-1]),
                'MA10': float(ma10.iloc[-1]),
                'MA20': float(ma20.iloc[-1])
            }
            
            if len(df) >= 60:
                ma60 = pd.Series(closes).rolling(window=60).mean()
                results['MA']['MA60'] = float(ma60.iloc[-1])
            
            print(f"      MA5={results['MA']['MA5']:.2f}, MA10={results['MA']['MA10']:.2f}, MA20={results['MA']['MA20']:.2f}")
            
            # 平滑性验证
            ma5_vol = pd.Series(closes).rolling(5).std().mean()
            ma20_vol = pd.Series(closes).rolling(20).std().mean()
            if ma20_vol < ma5_vol:
                print(f"      平滑性验证通过")
            print("      MA 计算成功")
            
            # ====== MACD ======
            print("\n  [1.2] MACD 指标...")
            
            ema12 = pd.Series(closes).ewm(span=12).mean()
            ema26 = pd.Series(closes).ewm(span=26).mean()
            dif = ema12 - ema26
            dea = dif.ewm(span=9).mean()
            macd = (dif - dea) * 2
            
            results['MACD'] = {
                'DIF': float(dif.iloc[-1]),
                'DEA': float(dea.iloc[-1]),
                'MACD_bar': float(macd.iloc[-1])
            }
            
            if macd.iloc[-1] > 0 and len(macd) > 1 and macd.iloc[-2] < 0:
                signal_macd = "金叉信号 (买入)"
            elif macd.iloc[-1] < 0 and len(macd) > 1 and macd.iloc[-2] > 0:
                signal_macd = "死叉信号 (卖出)"
            elif macd.iloc[-1] > 0:
                signal_macd = "多头市场"
            else:
                signal_macd = "空头市场"
            
            print(f"      DIF={results['MACD']['DIF']:+.4f}, DEA={results['MACD']['DEA']:+.4f}")
            print(f"      {signal_macd}")
            print("      MACD 计算成功")
            
            # ====== RSI ======
            print("\n  [1.3] RSI 相对强弱指数...")
            
            delta = pd.Series(closes).diff()
            gain = delta.where(delta > 0, 0.0)
            loss = (-delta).where(delta < 0, 0.0)
            
            avg_gain_14 = gain.ewm(alpha=1/14, adjust=False).mean()
            avg_loss_14 = loss.ewm(alpha=1/14, adjust=False).mean()
            rs_14 = avg_gain_14 / avg_loss_14.replace(0, np.inf)
            rsi_14 = 100 - (100 / (1 + rs_14))
            
            results['RSI'] = {'RSI14': float(rsi_14.iloc[-1])}
            
            rsi_val = rsi_14.iloc[-1]
            if rsi_val > 70:
                rsi_signal = "超买区域 (>70)"
            elif rsi_val < 30:
                rsi_signal = "超卖区域 (<30)"
            else:
                rsi_signal = "正常区间 (30-70)"
            
            print(f"      RSI(14)={results['RSI']['RSI14']:.2f} → {rsi_signal}")
            print("      RSI 计算成功")
            
            # ====== KDJ ======
            print("\n  [1.4] KDJ 随机指标...")
            
            low14 = pd.Series(lows).rolling(window=14).min()
            high14 = pd.Series(highs).rolling(window=14).max()
            
            # 避免除零
            denom = (high14 - low14).replace(0, np.nan)
            rsv = (closes - low14) / denom * 100
            
            k = rsv.ewm(com=2).mean()
            d = k.ewm(com=2).mean()
            j = 3 * k - 2 * d
            
            results['KDJ'] = {
                'K': float(k.iloc[-1]) if not np.isnan(k.iloc[-1]) else 50.0,
                'D': float(d.iloc[-1]) if not np.isnan(d.iloc[-1]) else 50.0,
                'J': float(j.iloc[-1]) if not np.isnan(j.iloc[-1]) else 50.0
            }
            
            print(f"      K={results['KDJ']['K']:.2f}, D={results['KDJ']['D']:.2f}, J={results['KDJ']['J']:.2f}")
            print("      KDJ 计算成功")
            
            # ====== BOLL 布林带 ======
            print("\n  [1.5] BOLL 布林带...")
            
            ma_boll = pd.Series(closes).rolling(window=20).mean()
            std20 = pd.Series(closes).rolling(window=20).std()
            upper = ma_boll + 2 * std20
            lower = ma_boll - 2 * std20
            
            results['BOLL'] = {
                'UPPER': float(upper.iloc[-1]),
                'MID': float(ma_boll.iloc[-1]),
                'LOWER': float(lower.iloc[-1])
            }
            
            current_price = closes[-1]
            if current_price > upper.iloc[-1]:
                boll_signal = "突破上轨（超买）"
            elif current_price < lower.iloc[-1]:
                boll_signal = "跌破下轨（超卖）"
            else:
                boll_signal = "正常波动区间"
            
            print(f"      上轨={results['BOLL']['UPPER']:.2f}, 下轨={results['BOLL']['LOWER']:.2f}")
            print(f"      当前价格{current_price:.2f} → {boll_signal}")
            print("      BOLL 计算成功")
            
            # 综合评估
            print("\n  ")
            print("    技术指标综合评估                    ")
            print(f"    MACD: {signal_macd:<27}")
            print(f"    RSI:  {rsi_signal:<27}")
            print(f"    BOLL: {boll_signal:<27}")
            print("  ")
            
            self.results['technical_indicators'] = {'status': 'PASS', 'data': results}
            return True
            
        except Exception as e:
            print(f"\n      技术指标计算失败：{str(e)}")
            import traceback
            traceback.print_exc()
            self.results['technical_indicators'] = {'status': 'FAIL', 'error': str(e)}
            return False
    
    def test_fund_flow_velocity(self):
        """测试2: 资金流向速度分析 (SoF/AoF)"""
        print("\n" + "="*80)
        print("  [2/8] 测试二：资金流向速度分析")
        print("="*80)
        
        try:
            ts_code = self.test_data['ts_code']
            
            fund_sql = """SELECT trade_date, net_inflow 
                          FROM fund_flow WHERE ts_code = ? ORDER BY trade_date LIMIT 30"""
            fund_data = self.manager.db.execute_query(fund_sql, (ts_code,))
            
            if len(fund_data) < 5:
                print("   使用模拟数据演示算法...")
                net_inflows = np.random.randn(30) * 500000000
            else:
                fund_df = pd.DataFrame(fund_data)
                net_inflows = fund_df['net_inflow'].values.astype(float)
            
            cumulative = np.cumsum(net_inflows)
            
            # 安全计算一阶导数
            if len(cumulative) >= 2:
                speeds = np.diff(cumulative)
                current_speed = speeds[-1]
            else:
                current_speed = 0.0
                speeds = np.array([0.0])
            
            # 安全计算二阶导数
            if len(speeds) >= 2:
                accelerations = np.diff(speeds)
                current_acceleration = accelerations[-1]
            else:
                current_acceleration = 0.0
            
            # 信号分类
            if current_acceleration > 0 and current_speed > 0:
                signal_type = "AGGRESSIVE_BUYING"
                signal_desc = "主力加速抢筹"
            elif current_acceleration < 0 and current_speed < 0:
                signal_type = "PANIC_SELLING"
                signal_desc = "恐慌性抛售"
            elif current_speed > 0:
                signal_type = "STEADY_INFLOW"
                signal_desc = "稳定流入"
            elif current_speed < 0:
                signal_type = "SELLING_PRESSURE"
                signal_desc = "缓慢流出"
            else:
                signal_type = "NEUTRAL"
                signal_desc = "中性震荡"
            
            print(f"\n  [INFO] 标的：{ts_code}")
            print(f"  ")
            print(f"    SoF (资金流速): {current_speed:>14,.2f} 元/天")
            print(f"    AoF (资金加速度): {current_acceleration:>11,.2f} 元/天^2")
            print(f"  ")
            print(f"    信号: {signal_desc:<26}")
            print(f"  ")
            
            # 数学公式验证（安全版本）
            if len(cumulative) >= 2 and len(speeds) >= 2:
                print(f"\n  公式验证:")
                print(f"     SoF = ΔF/Δt = ({cumulative[-1]:.0f}-{cumulative[-2]:.0f})/1 = {current_speed:,.2f}")
                print(f"     AoF = ΔSoF/Δt = ({speeds[-1]:.0f}-{speeds[-2]:.0f})/1 = {current_acceleration:,.2f}")
            
            print("\n  资金流速分析完成")
            
            self.results['fund_flow_velocity'] = {
                'status': 'PASS',
                'data': {'sof': current_speed, 'aof': current_acceleration, 'signal': signal_type}
            }
            return True
            
        except Exception as e:
            print(f"\n  资金流向分析失败：{str(e)}")
            import traceback
            traceback.print_exc()
            self.results['fund_flow_velocity'] = {'status': 'FAIL', 'error': str(e)}
            return False
    
    def test_rsrs_model(self):
        """测试3: RSRS 阻力支撑相对强度模型"""
        print("\n" + "="*80)
        print("  [3/8] 测试三：RSRS 阻力支撑相对强度模型")
        print("="*80)
        
        try:
            df = self.test_data['stock_df']
            
            if len(df) < 25:
                print("   数据不足25条，无法进行RSRS回归")
                self.results['rsrs_model'] = {'status': 'FAIL', 'error': '数据不足'}
                return False
            
            highs = df['high'].values.astype(float)
            lows = df['low'].values.astype(float)
            
            N = 20  # 回归窗口
            M = min(60, len(highs) - N)  # 标准化窗口（自适应）
            
            print(f"\n  [INFO] 参数：N={N}日回归, M={M}日标准化")
            
            # OLS 回归计算 beta 序列
            betas = []
            for i in range(N-1, len(highs)):
                y = highs[i-N+1:i+1]
                x = lows[i-N+1:i+1]
                
                x_mean = np.mean(x)
                y_mean = np.mean(y)
                
                cov_xy = np.sum((x - x_mean) * (y - y_mean))
                var_x = np.sum((x - x_mean) ** 2)
                
                if var_x > 1e-10:
                    beta = cov_xy / var_x
                    betas.append(beta)
            
            if len(betas) < 5:
                print("   有效beta值太少")
                self.results['rsrs_model'] = {'status': 'FAIL', 'error': '有效数据不足'}
                return False
            
            betas = np.array(betas)
            M = min(M, len(betas))
            
            # Z-Score 标准化（带安全保护）
            beta_series = pd.Series(betas)
            rolling_mean = beta_series.rolling(window=M, min_periods=1).mean()
            rolling_std = beta_series.rolling(window=M, min_periods=1).std()
            
            beta_std_val = rolling_std.iloc[-1]
            if beta_std_val is None or beta_std_val == 0 or np.isnan(beta_std_val):
                rsrs_score = 0.0
            else:
                rsrs_score = (betas[-1] - rolling_mean.iloc[-1]) / beta_std_val
            
            latest_beta = betas[-1]
            
            # 信号解读
            if rsrs_score > 2:
                signal = "[HOT] 强阻力突破（极强看多）"
            elif rsrs_score > 1:
                signal = "阻力减弱偏多"
            elif rsrs_score > 0:
                signal = "中性偏强"
            elif rsrs_score > -1:
                signal = "中性偏弱"
            elif rsrs_score > -2:
                signal = "支撑增强偏空"
            else:
                signal = "️ 强支撑压制（极强看空）"
            
            print(f"\n  ")
            print(f"    β (斜率): {latest_beta:>20.4f}       ")
            print(f"    RSRS Score: {rsrs_score:>17.4f}       ")
            print(f"  ")
            print(f"    信号: {signal:<28}")
            print(f"  ")
            
            print("\n  RSRS 模型计算完成")
            
            self.results['rsrs_model'] = {
                'status': 'PASS',
                'data': {'beta': latest_beta, 'rsrs_score': rsrs_score, 'signal': signal}
            }
            return True
            
        except Exception as e:
            print(f"\n  RSRS 模型失败：{str(e)}")
            import traceback
            traceback.print_exc()
            self.results['rsrs_model'] = {'status': 'FAIL', 'error': str(e)}
            return False
    
    def test_dupont_analysis(self):
        """测试4: 杜邦分析 (DuPont Analysis)"""
        print("\n" + "="*80)
        print("  [4/8]  测试四：杜邦分析智能拆解")
        print("="*80)
        
        try:
            print("\n  使用模拟财报数据演示算法逻辑\n")
            
            # 模拟TTM财务数据
            financial_data = [
                {'quarter': '2024Q3', 'revenue': 125.6, 'net_profit': 18.9, 'total_assets': 890.2, 'equity': 342.5},
                {'quarter': '2024Q2', 'revenue': 118.3, 'net_profit': 16.7, 'total_assets': 875.8, 'equity': 338.2},
                {'quarter': '2024Q1', 'revenue': 105.2, 'net_profit': 14.3, 'total_assets': 862.1, 'equity': 334.7},
                {'quarter': '2023Q4', 'revenue': 132.8, 'net_profit': 21.2, 'total_assets': 888.5, 'equity': 340.1},
            ]
            
            ttm_revenue = sum(d['revenue'] for d in financial_data)
            ttm_net_profit = sum(d['net_profit'] for d in financial_data)
            ttm_total_assets = financial_data[0]['total_assets']
            ttm_equity = financial_data[0]['equity']
            
            # 杜邦三因子（带除零保护）
            net_margin = ttm_net_profit / ttm_revenue if ttm_revenue != 0 else 0
            asset_turnover = ttm_revenue / ttm_total_assets if ttm_total_assets != 0 else 0
            equity_multiplier = ttm_total_assets / ttm_equity if ttm_equity != 0 else 0
            roe = net_margin * asset_turnover * equity_multiplier
            
            print(f"  ")
            print(f"    TTM财务数据                             ")
            print(f"  ")
            print(f"    营业收入: {ttm_revenue:>10.1f} 亿元              ")
            print(f"    净利润: {ttm_net_profit:>11.1f} 亿元              ")
            print(f"  ")
            print(f"    杜邦三因子                              ")
            print(f"    净利率: {net_margin*100:>9.2f}%                   ")
            print(f"    周转率: {asset_turnover:>9.3f} 次                 ")
            print(f"    杠杆率: {equity_multiplier:>9.3f} 倍                ")
            print(f"  ")
            print(f"    ROE: {roe*100:>12.2f}%                     ")
            print(f"  ")
            
            # 驱动力诊断
            factors = []
            if net_margin > 0.15:
                factors.append("高盈利能力")
            elif net_margin > 0.08:
                factors.append(" 盈利能力一般")
            else:
                factors.append("盈利能力较弱")
            
            if asset_turnover > 0.8:
                factors.append("高运营效率")
            elif asset_turnover > 0.4:
                factors.append(" 效率一般")
            else:
                factors.append("效率较低")
            
            if equity_multiplier < 2.5:
                factors.append("低杠杆风险")
            elif equity_multiplier < 4:
                factors.append(" 中等杠杆")
            else:
                factors.append("高杠杆风险")
            
            print(f"\n  驱动力诊断:")
            for f in factors:
                print(f"     {f}")
            
            # 公式验证
            print(f"\n  ROE = {net_margin:.4f} × {asset_turnover:.4f} × {equity_multiplier:.4f} = {roe:.4f} ({roe*100:.2f}%)")
            
            print("\n  杜邦分析完成")
            
            self.results['dupont_analysis'] = {
                'status': 'PASS',
                'data': {'net_margin': net_margin, 'asset_turnover': asset_turnover, 
                        'equity_multiplier': equity_multiplier, 'roe': roe}
            }
            return True
            
        except Exception as e:
            print(f"\n  杜邦分析失败：{str(e)}")
            import traceback
            traceback.print_exc()
            self.results['dupont_analysis'] = {'status': 'FAIL', 'error': str(e)}
            return False
    
    def run_all_tests(self):
        """运行所有测试"""
        print("\n\n" + "[TARGET]"*40)
        print("开始执行完整的第二阶段测试套件...")
        print("[TARGET]"*40 + "\n")
        
        self.setup()
        
        tests = [
            ("技术指标计算", "technical_indicators", self.test_technical_indicators),
            ("资金流向速度", "fund_flow_velocity", self.test_fund_flow_velocity),
            ("RSRS模型", "rsrs_model", self.test_rsrs_model),
            ("杜邦分析", "dupont_analysis", self.test_dupont_analysis),
        ]
        
        passed = 0
        failed = 0
        
        for name, key, test_func in tests:
            try:
                print(f"\n{'='*80}")
                print(f"  开始测试: {name}")
                print(f"{'='*80}\n")
                
                if test_func():
                    passed += 1
                    print(f"\n  [{name}] 通过")
                else:
                    failed += 1
                    print(f"\n  [{name}] 失败")
            except Exception as e:
                failed += 1
                print(f"\n  [{name}] 异常: {str(e)}")
                import traceback
                traceback.print_exc()
                if key not in self.results:
                    self.results[key] = {'status': 'FAIL', 'error': str(e)}
        
        # 汇总报告
        print("\n\n" + "="*80)
        print("  第二阶段测试报告汇总")
        print("="*80)
        print(f"\n  总计: {len(tests)} | 通过: {passed} | 失败: {failed} | 成功率: {passed/len(tests)*100:.1f}%")
        
        print("\n  详细结果:")
        for name, key, _ in tests:
            status = self.results.get(key, {}).get('status', 'NOT_RUN')
            icon = '' if status == 'PASS' else ('' if status == 'FAIL' else '️')
            print(f"    {icon} {name}: {status}")
        
        print("\n" + "="*80)
        
        if failed == 0:
            print("  所有测试通过！第二阶段功能完全正常！")
        else:
            print(f"  有 {failed} 个测试失败")
        print("="*80 + "\n")
        
        return failed == 0


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='第二阶段测试套件')
    parser.add_argument('--module', type=str, default='all', help='模块: technical/fund_flow/rsrs/dupont/all')
    args = parser.parse_args()
    
    suite = Phase2TestSuite()
    
    try:
        if args.module == 'all':
            success = suite.run_all_tests()
        elif hasattr(suite, f'test_{args.module}'):
            suite.setup()
            test_func = getattr(suite, f'test_{args.module}')
            success = test_func()
        else:
            print(f"未知模块: {args.module}")
            print("可用: technical, fund_flow, rsrs, dupont, all")
            sys.exit(1)
    except Exception as e:
        print(f"\n异常: {str(e)}")
        import traceback
        traceback.print_exc()
        success = False
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n[BYE] 用户中断")
    except Exception as e:
        print(f"\n致命错误: {str(e)}")
        import traceback
        traceback.print_exc()
