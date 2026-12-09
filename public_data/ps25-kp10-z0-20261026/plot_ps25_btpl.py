"""PS25 figure using the shared journal style and selected two-tier layout."""
import argparse
import csv
import sys
from pathlib import Path
from collections import defaultdict
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator,FuncFormatter,NullFormatter,LogLocator

DATA=Path(__file__).resolve().parent
sys.path.insert(0, str(DATA.parent / 'scripts'))
from cosmology_plot_style import (
    MODEL_COLORS, apply_journal_style, format_axes, format_redshift, panel_label,
)

apply_journal_style()
plt.rcParams.update({"axes.labelsize": 13, "legend.fontsize": 12})
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output',type=Path,default=DATA.parents[1]/'power-spectrum-btpl.png')
parser.add_argument('--ratio-scale', choices=['linear', 'log', 'symlog-difference'], default='symlog-difference',
                    help='Ratio-axis display; symlog-difference shows 100*(BT/PL-1).')
args=parser.parse_args()
OUT=args.output
OUT.parent.mkdir(parents=True,exist_ok=True)
zs=[0,1.0717968600643704,3.4410805658271204,8.519850605215494]
spec=defaultdict(list);rat=defaultdict(list)
for row in csv.DictReader((DATA/'spectra.csv').open()):
    if int(row['displayed']):spec[row['model'],round(float(row['redshift']),3)].append((float(row['k_hMpc']),float(row['P_sim'])))
for row in csv.DictReader((DATA/'ratios.csv').open()):
    rat[row['model'],round(float(row['redshift']),3)].append((float(row['k_hMpc']),float(row['BT_over_PL'])))
models=['pl','kp1','kp10']; markers=['o','^','s']
labels=['PL',r'BT $k_p=1$',r'BT $k_p=10$']
limits=[(.97,1.50),(.97,2.05),(.97,2.65),(.90,6.20)]
ticks=[[1,1.2,1.5],[1,1.3,1.6,1.9],[1,1.5,2,2.5],[1,2,4,6]]


def log_spaced_markevery(k_values, count=14, offset=0):
    """Select visually uniform marker indices along a logarithmic wavenumber axis."""
    n = len(k_values)
    if n <= count:
        return slice(None)
    log_k = np.log10(k_values)
    edges = np.linspace(log_k[0], log_k[-1], count + 1)
    idx = []
    for c_i in range(count):
        lo, hi = edges[c_i], edges[c_i + 1]
        sub = lo + ((offset % 3) + 0.5) / 3.0 * (hi - lo)
        idx.append(int(np.argmin(np.abs(log_k - sub))))
    return sorted(set(idx))


colors=[MODEL_COLORS[name] for name in ['PL','BT1','BT10']]
fig=plt.figure(figsize=(7.8,6.45))
outer=fig.add_gridspec(2,2,left=.108,right=.982,bottom=.083,top=.925,
                      hspace=.15,wspace=.32)
pairs=[]
for i,z in enumerate(zs):
    sub=outer[i//2,i%2].subgridspec(2,1,height_ratios=[2.5,1.15],hspace=.045)
    p=fig.add_subplot(sub[0], sharex=pairs[0][0] if pairs else None)
    r=fig.add_subplot(sub[1],sharex=p)
    pairs.append((p,r))
    for ax in (p,r):
        ax.set_xscale('log');ax.set_xlim(2.4,68.0)
        ax.xaxis.set_major_locator(FixedLocator([3,5,10,20,40,60]))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v,_:f'{v:g}'))
        ax.xaxis.set_minor_formatter(NullFormatter())
        format_axes(ax, grid=True)
        ax.set_axisbelow(True)
    p.set_yscale('log');p.yaxis.set_minor_formatter(NullFormatter())
    for j,m in enumerate(models):
        xy=np.array(sorted(spec[m,round(z,3)]))
        p.plot(xy[:,0],xy[:,1],color=colors[j],
               ls=['-','-','--'][j],marker=markers[j],
               markevery=log_spaced_markevery(xy[:,0], count=14, offset=j),
               mfc='white',mew=.8,zorder=3-j*.1)
        if m!='pl':
            xy=np.array(sorted(rat[m,round(z,3)]))
            ratio_y = 100.0 * (xy[:,1] - 1.0) if args.ratio_scale == 'symlog-difference' else xy[:,1]
            r.plot(xy[:,0],ratio_y,color=colors[j],
                   ls='-' if j==1 else '--',marker=markers[j],
                   markevery=log_spaced_markevery(xy[:,0], count=14, offset=j),
                   mfc='white',mew=.8)
    allp=[v for m in models for k,v in spec[m,round(z,3)]]
    p.set_ylim(min(allp)/1.3,max(allp)*1.55)
    panel_label(p, rf'$z={format_redshift(z)}$', loc=(.94,.90),
                ha='right', fontsize=plt.rcParams['axes.titlesize'])
    p.tick_params(labelbottom=False)
    if args.ratio_scale == 'symlog-difference':
        r.set_yscale('symlog', linthresh=1.0, linscale=0.65)
        r.set_ylim(100.0*(limits[i][0]-1.0), 100.0*(limits[i][1]-1.0))
        # Add headroom in display coordinates so all symlog panels gain equal space.
        transform = r.yaxis.get_transform()
        lower, upper = transform.transform(r.get_ylim())
        padded_upper = transform.inverted().transform(upper + 0.12 * (upper - lower))
        r.set_ylim(top=float(padded_upper))
        y_lo_t, y_hi_t = transform.transform(r.get_ylim())
        span_t = y_hi_t - y_lo_t
        visible_ticks = [
            v for v in (-10, -1, 0, 1, 10, 100, 500)
            if (y_lo_t + 0.03 * span_t) <= float(transform.transform(v)) <= (y_hi_t - 0.04 * span_t)
        ]
        r.yaxis.set_major_locator(FixedLocator(visible_ticks))
        r.yaxis.set_minor_locator(FixedLocator([]))
    else:
        r.set_yscale(args.ratio_scale)
        r.set_ylim(*limits[i])
        r.yaxis.set_major_locator(FixedLocator(ticks[i]))
        if args.ratio_scale == 'log':
            r.yaxis.set_minor_locator(FixedLocator([]))
    r.yaxis.set_major_formatter(FuncFormatter(lambda v,_:f'{v:g}'))
    r.axhline(0 if args.ratio_scale == 'symlog-difference' else 1,color='.45',lw=.9,ls=':',zorder=0)
    r.tick_params(labelbottom=(i//2 == 1))
    if i%2==0:p.set_ylabel(r'$P(k)\ [h^{-3}\,\mathrm{Mpc}^{3}]$',labelpad=5)
    r.set_ylabel(r'$\Delta P/P_{\rm PL}\ [\%]$' if args.ratio_scale == 'symlog-difference' else 'BT / PL',labelpad=5)
    # Keep every local ratio scale visible: ranges differ between epochs.
handles=[Line2D([],[],color=c,marker=m,ls=['-','-','--'][j],
                mfc='white',mew=.8,label=l)
         for j,(c,m,l) in enumerate(zip(colors,markers,labels))]
fig.legend(handles=handles,loc='upper center',ncol=3,frameon=False,
           bbox_to_anchor=(.54,.991),columnspacing=2.8)
fig.supxlabel(r'$k\ [h\,\mathrm{Mpc}^{-1}]$', y=.018, fontsize=plt.rcParams['axes.labelsize'])
fig.savefig(OUT)
plt.close(fig)
print('saved',OUT)
