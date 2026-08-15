"""Separation and beneficiation module"""
import numpy as np

class PSASeparation:
    """Pressure swing adsorption for H2 purification"""
    def __init__(self, target_purity: float = 99.9):
        self.target_purity = target_purity
        self.recovery = 0.85  # 85% H2 recovery
        
    def separate(self, n_H2: float, n_CH4: float):
        """Separate H2 from CH4"""
        x_H2_feed = n_H2 / (n_H2 + n_CH4)
        n_H2_product = n_H2 * self.recovery
        n_H2_reject = n_H2 * (1 - self.recovery)
        purity = (n_H2_product / (n_H2_product + 0.001 * n_CH4)) * 100
        return {'H2_product': n_H2_product, 'H2_purity': min(purity, self.target_purity)}

class GraphiteSeparation:
    """Graphite separation from catalyst"""
    def __init__(self):
        self.efficiency = 0.95
    
    def separate(self, m_graphite: float, m_catalyst: float):
        """Separate graphite from catalyst particles"""
        graphite_recovered = m_graphite * self.efficiency
        catalyst_recovered = m_catalyst * 0.95
        return {'graphite': graphite_recovered, 'catalyst': catalyst_recovered}

class IronBeneficiation:
    """Iron ore beneficiation"""
    def __init__(self):
        self.upgrade_factor = 6.9  # From patent: 12.9% to 88.8%
    
    def beneficiate(self, m_ore: float, Fe_content_initial: float):
        """Beneficiate low-grade ore"""
        Fe_upgraded = Fe_content_initial * self.upgrade_factor
        mass_upgraded = m_ore * (Fe_content_initial / Fe_upgraded)
        return {'mass': mass_upgraded, 'Fe_content': Fe_upgraded}

if __name__ == "__main__":
    print("Separation module test")
    psa = PSASeparation()
    result = psa.separate(n_H2=100, n_CH4=10)
    print(f"H2 purity: {result['H2_purity']:.1f}%")
