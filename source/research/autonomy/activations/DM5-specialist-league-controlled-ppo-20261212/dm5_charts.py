"""Descriptive training curves only. Never used for model choice."""
from dm5_models import *
import numpy as np
labels={'latest_self':'最新自身','history_self':'历史自身','DM3_D1':'固定 DM3','DM4_D1':'固定 DM4','dm2-D1-selfplay-anchor':'固定 DM2',
        '5f11d3b72fed':'龙头地鼠','e6107fa610f3':'地鼠 e610','6237e143a5c3':'火焰鸡多龙','deffb774eab7':'长耳兔','27d93fec501f':'皮皮厄诡椪',
        '43e36f74babd':'纯多龙','6d5d118c8d17':'呆呆王','a70ee44f2826':'岩殿居蟹','cabd798b2c01':'胡地','d72a3e26a900':'高速草系',
        **dict(zip(GROUPS.values(),['S1 火焰鸡槽','S2 长耳兔槽','S3 皮皮槽']))}
def period(health,i,j):
    before=health[i-1] if i else {'total_DM5_BO3':0,'total_DM5_unique':0,'cumulative_seats':{}}
    after=health[j-1];seats={}
    def stats(q):
        w,l,d=map(int,q);n=w+l+d
        return dict(w=w,l=l,d=d,n=n,strict=w/n if n else None,score=(w+.5*d)/n if n else None)
    totals=np.zeros((2,3),dtype=int)
    for key,pair in after['cumulative_seats'].items():
        rows=np.array(pair)-np.array(before['cumulative_seats'].get(key,[[0,0,0],[0,0,0]]))
        check(rows.min()>=0,'nonmonotone seat count')
        seats[key]={'both':stats(rows.sum(axis=0)),'0':stats(rows[0]),'1':stats(rows[1])}
        totals+=rows
    n=after['total_DM5_BO3']-before['total_DM5_BO3']
    check(int(totals.sum())==n,'complete training BO3 conservation')
    chunk=health[i:j]
    return dict(updates=[i+1,j],version_range=[chunk[0]['version'],after['version']],overall=stats(totals.sum(axis=0)),
        by_seat=[stats(row) for row in totals],opponents=seats,unique=after['total_DM5_unique']-before['total_DM5_unique'],
        means={key:float(np.mean([r[key] for r in chunk])) for key in ('approx_kl','value_loss','policy_loss','grad_norm','entropy','successful_first_epoch_fraction','successful_full_update_fraction')},
        kl_stops=sum(r['KL_stopped_optimizer'] for r in chunk),steps=sum(r['completed_optimizer_steps'] for r in chunk),
        logp_max=max(r['sampler_learner']['max_abs'] for r in chunk),max_ratio_diff=max(r['sampler_learner']['first_batch_ratio_max_abs'] for r in chunk))
def report(h,k,result):
    runs=h['by_branch'][k]
    costs=[load(ROOT/'runs'/rid/'ACCOUNTING.json') for rid in runs]
    compute=sum(q['GPU_seconds'] for q in costs);health=result['model_health']
    cuts=[(i*len(health)+1)//3 for i in range(4)]
    sections=[period(health,i,j) for i,j in zip(cuts,cuts[1:])]
    complete=period(health,0,len(health))
    check(complete['overall']['n']==result['new_complete_BO3'] and complete['unique']==result['new_effective_unique'] and complete['max_ratio_diff']<=1e-6,'overall counts')
    return dict(arm=k,sections=sections,overall=complete,mean_type='unweighted over whole updates, within updates successful steps only',
      GPU_seconds=compute,BO3_hour=result['new_complete_BO3']*3600/compute,unique_hour=result['new_effective_unique']*3600/compute,
      endpoint=result['endpoint'],version=result['latest_recovery_point']['version'],updates=result['updates'],last_entropy=health[-1]['entropy'],
      max_gap=max(row['max_gap'] for row in costs),GPU_wall=sum(q['GPU_wall_seconds'] for q in costs),wait=sum(q['shared_wait'] for q in costs),
      costs=[ref(ROOT/'runs'/rid/'ACCOUNTING.json') for rid in runs],cold=ref(ROOT/'runs'/h['finished'][k]['run']/'remote-results/DM5_FINAL_COLD.json'),
      reductions=result['minibatch_reductions'])
def plot(h):
    os.environ['MPLCONFIGDIR']=str(M/'.matplotlib-cache')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.ticker as tick
    plt.rcParams.update({'font.sans-serif':['Microsoft YaHei','SimHei','DejaVu Sans'],'axes.unicode_minus':False,
       'figure.dpi':145,'font.size':10,'figure.facecolor':'white','axes.spines.right':False,'axes.spines.top':False,
       'axes.edgecolor':'#afbbc9','axes.labelcolor':'#304965','text.color':'#142b44','axes.titleweight':'bold'})
    colors={'A':'#2062a3','B':'#b94b2a'};names={'A':'A 原联盟','B':'B 专精联盟'}
    output={};allrows={};reports={}
    def finish(fig,name):
        file=M/(name+'.png')
        if not file.exists():fig.savefig(file,bbox_inches='tight',pad_inches=.24,dpi=160)
        plt.close(fig);output[name]=ref(file)
    def style(ax):
        ax.set_axisbelow(True);ax.grid(axis='y',color='#e1e6ed',lw=.75)
    def path(ax,x,y,c):
        ax.plot(x,y,lw=1.1,alpha=.45,color=c)
        sm=np.convolve(y,np.ones(7)/7,'valid')
        ax.plot(x[6:],sm,color=c,lw=2)
    for k in 'AB':
        doc=load(M/f'PPO_RESULT_{k}.json');health=doc['model_health'];allrows[k]=health;rep=reports[k]=report(h,k,doc)
        fig,axs=plt.subplots(3,2,figsize=(12,9.5),layout='constrained',sharex=True)
        x=np.arange(len(health))+1
        for ax,(key,title) in zip(axs.flat,[('approx_kl','平均 KL'),('entropy','策略熵'),('policy_loss','策略损失'),('value_loss','价值损失'),('grad_norm','裁剪前梯度范数'),('successful_first_epoch_fraction','首轮有效覆盖率')]):
            y=[q[key] for q in health];path(ax,x,y,colors[k]);style(ax)
            ax.set_title(title,loc='left',fontsize=12)
            if key.startswith('successful'):ax.yaxis.set_major_formatter(tick.PercentFormatter(1));ax.set_ylim(0,1.06)
            if key=='approx_kl':
                for i,q in enumerate(health):
                    if q['KL_stopped_optimizer']:ax.axvline(i+1,color='#c83920',alpha=.18,linewidth=1.1)
            if ax in axs[-1]:ax.set_xlabel('本阶段完整更新次数')
        fig.suptitle('DM5  '+names[k]+'   |   PPO 训练健康度       细线为单次更新，粗线为最近 7 次平均',fontsize=14)
        finish(fig,'PPO_HEALTH_'+k)
        keys=list(rep['overall']['opponents']);fig,ax=plt.subplots(figsize=(12,7.5),layout='constrained')
        for j,(color,label) in enumerate(zip(['#8696a7','#317aaf','#c7552e'],['前段','中段','后段'])):
            for i,key in enumerate(keys):
                record=rep['sections'][j]['opponents'].get(key,{}).get('both')
                if record and record['n']:
                    ax.scatter(record['strict']*100,i+(j-1)*.19,color=color,s=33,label=label if i==0 else None,zorder=4)
        ax.set_yticks(range(len(keys)),[labels.get(key,labels.get(key[-12:],key))+'    n='+str(rep['overall']['opponents'][key]['both']['n']) for key in keys])
        ax.set_xticks(range(0,101,10));ax.set_xlim(-1,101);ax.xaxis.set_major_formatter(tick.PercentFormatter(100))
        ax.axvline(50,ls='--',lw=.9,c='#314964');style(ax)
        ax.legend(loc='lower center',bbox_to_anchor=(.5,-.12),ncol=3,frameon=False)
        ax.set_title('DM5  '+names[k]+'   |   各训练槽位严格胜率，按完整更新三等分，n 为全程 BO3 数',loc='left',pad=18)
        finish(fig,'PPO_TRAIN_OPPONENT_WIN_RATES_'+k)
    fig,axs=plt.subplots(2,2,figsize=(12,7.5),layout='constrained')
    for k in 'AB':
        v=allrows[k];x=np.arange(len(v))+1
        data=[[row['total_DM5_unique']/1000 for row in v],[100*period(v,max(0,i-6),i+1)['overall']['score'] for i in range(len(v))],
              [row['entropy'] for row in v],[row['sampler_learner']['max_abs'] for row in v]]
        for ax,series,title in zip(axs.flat,data,['累计有效唯一决策（千）','最近 7 次更新训练得分率（%）','策略熵','采样端与学习端最大对数概率差']):
            ax.plot(x,series,label=names[k],color=colors[k],lw=1.65)
            ax.set_title(title,loc='left',fontsize=12);style(ax);ax.set_xlabel('完整更新次数')
    axs[0,0].legend(frameon=False);axs[1,1].set_yscale('log')
    fig.suptitle('DM5 两条训练轨迹   |   训练联盟不同，训练得分率仅用于过程诊断',fontsize=15)
    finish(fig,'PPO_TRAINING_COMPARISON')
    output['summary']=locked('PPO_TRAINING_SUMMARY.json',reports)
    return output
