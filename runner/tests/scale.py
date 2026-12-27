"""Bounded, maximal legal input. No untrusted code is ever executed here."""

N = 200000
GENERATE = r"""#include <iostream>
int main() {
    int seed;
    std::cin>>seed;
    std::ios::sync_with_stdio(false);
    std::cout<<"200000 200000\n";
    for(int i=0;i<200000;i++)std::cout<<"-1000000000"<<(i+1==200000?'\n':' ');
    for(int i=0;i<200000;i++)std::cout<<"100000 200000\n";
}"""

SOLUTION = r"""#include <cstdio>
long long prefix[200001];
int main() {
    int n,q;
    if(scanf("%d%d",&n,&q)!=2)return 1;
    for(int i=1;i<=n;i++){
        int x;
        if(scanf("%d",&x)!=1)return 1;
        prefix[i]=prefix[i-1]+x;
    }
    for(int i=0;i<q;i++){
        int l,r;
        if(scanf("%d%d",&l,&r)!=2)return 1;
        printf("%lld\n",prefix[r]-prefix[l-1]);
    }
}"""

VALIDATE = r"""#include <cstdio>
int main(){
    int n,q,x,l,r;
    if(scanf("%d%d",&n,&q)!=2||n!=200000||q!=200000)return 1;
    for(int i=0;i<n;i++)if(scanf("%d",&x)!=1||x!=-1000000000)return 1;
    for(int i=0;i<q;i++)if(scanf("%d%d",&l,&r)!=2||l<1||r>n||l>r)return 1;
    return scanf("%d",&x)==EOF?0:1;
}"""

# Deliberately independent oracle for the all-equal family checked by VALIDATE.
ORACLE = r"""#include <cstdio>
int main(){
    int n,q,x,l,r;
    if(scanf("%d%d",&n,&q)!=2)return 1;
    for(int i=0;i<n;i++)if(scanf("%d",&x)!=1||x!=-1000000000)return 1;
    for(int i=0;i<q;i++){
        if(scanf("%d%d",&l,&r)!=2)return 1;
        printf("%lld\n",1LL*x*(r-l+1));
    }
}"""


def sample():
    return {
        "name": "n=q=200000",
        "input": "200000 200000\n" + ("-1000000000 " * N).rstrip() + "\n" + "100000 200000\n" * N,
        "expected": "-100001000000000\n" * N,
    }
